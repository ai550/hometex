import json
import logging
import os
import re
import resource
import subprocess
import tempfile
import time
from pathlib import Path

from common import (
    LOG_FORMAT,
    MAX_LOG,
    MAX_PDF,
    MAX_REQUEST,
    atomic_bytes,
    atomic_json,
    log_level,
    validate_project,
)

logger = logging.getLogger("hometex.compiler")

SPOOL = Path(os.environ.get("HOMETEX_SPOOL", "/spool"))
WORK = Path(os.environ.get("HOMETEX_WORK", "/tmp"))
TECTONIC = os.environ.get("HOMETEX_TECTONIC", "tectonic")
TIMEOUT = 25


def tectonic_command(main_name, outdir):
    """Tectonic runs every pass (and BibTeX) itself, offline, with shell escape and other unsafe features off."""
    return [
        TECTONIC,
        "--untrusted",
        "--only-cached",
        "--chatter",
        "minimal",
        "--color",
        "never",
        "--keep-logs",
        "--outdir",
        str(outdir),
        "./" + main_name,
    ]


def tectonic_env(work):
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(work),
        "TMPDIR": str(work),
        "XDG_CACHE_HOME": str(work),
    }
    # The read-only cache made when the image was built: the only TeX files a build can use.
    if cache := os.environ.get("TECTONIC_CACHE_DIR"):
        env["TECTONIC_CACHE_DIR"] = cache
    return env


def write_sources(project, source_path):
    folder_names = {folder["id"]: folder["name"] for folder in project["folders"]}
    for folder in folder_names.values():
        (source_path / folder).mkdir()
    for file in project["files"]:
        parent = source_path / folder_names[file["folderId"]] if "folderId" in file else source_path
        (parent / file["name"]).write_text(file["source"], encoding="utf-8")


def read_tail(stream):
    """The last MAX_LOG bytes of a stream, and whether anything before them was left out."""
    stream.seek(0, os.SEEK_END)
    length = stream.tell()
    stream.seek(max(0, length - MAX_LOG))
    return stream.read(MAX_LOG), length > MAX_LOG


def build_log(output, transcript_path):
    """TeX's transcript (on success), then Tectonic's warnings or errors, cut to the last MAX_LOG bytes."""
    parts, omitted = [], False
    if transcript_path is not None and transcript_path.is_file():
        with transcript_path.open("rb") as transcript:
            text, cut = read_tail(transcript)
        parts.append(text.strip())
        omitted |= cut
    text, cut = read_tail(output)
    parts.append(text.strip())
    omitted |= cut
    data = b"\n\n".join(part for part in parts if part)
    if len(data) > MAX_LOG:
        data, omitted = data[-MAX_LOG:], True
    log = data.decode("utf-8", errors="replace").strip()
    return "[Earlier output omitted]\n" + log if omitted else log


def read_pdf(pdf_path):
    """The PDF's bytes, or None when it is missing, too large or not a PDF."""
    if not pdf_path.is_file():
        return None
    with pdf_path.open("rb") as stream:
        pdf = stream.read(MAX_PDF + 1)
    if len(pdf) > MAX_PDF or not pdf.startswith(b"%PDF-"):
        return None
    return pdf


def compile_tex(project):
    with tempfile.TemporaryDirectory(prefix="hometex-", dir=WORK) as temp:
        work = Path(temp)
        source_path = work / "source"
        source_path.mkdir()
        result_path = work / "result"
        result_path.mkdir()
        write_sources(project, source_path)
        main_name = project["files"][0]["name"]
        with (work / "compile.log").open("w+b") as output:
            try:
                # The single worker process applies its resource limits before launching Tectonic.
                result = subprocess.run(
                    tectonic_command(main_name, result_path),
                    cwd=source_path,
                    env=tectonic_env(work),
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    timeout=TIMEOUT,
                    check=False,
                )
                status, fallback = result.returncode, "No PDF produced."
            except subprocess.TimeoutExpired:
                status, fallback = -1, f"The build timed out after {TIMEOUT} seconds."
            # On failure Tectonic's own output already holds the end of the transcript.
            stem = Path(main_name).stem
            log = build_log(output, result_path / (stem + ".log") if status == 0 else None)
        if status == 0:
            if (pdf := read_pdf(result_path / (stem + ".pdf"))) is not None:
                return {"ok": True, "log": log}, pdf
            fallback = "The PDF is missing, invalid or exceeds 8 MiB."
        return {"ok": False, "log": f"{fallback}\n\n{log}".strip()}, None


def log_result(name, response, pdf, duration):
    if pdf is not None:
        logger.info("Build %s succeeded in %.1fs (%d byte PDF)", name, duration, len(pdf))
    else:
        # The first line is HomeTeX's own reason. The rest is TeX output, which can quote the document.
        reason = response["log"].partition("\n")[0]
        logger.warning("Build %s failed in %.1fs: %s", name, duration, reason)


def run_job(job):
    request = job / "request.json"
    if not request.is_file() or (job / "result.json").exists():
        return
    logger.info("Build %s started", job.name)
    started = time.monotonic()
    try:
        with request.open("rb") as source:
            raw = source.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise ValueError("Project exceeds the text limit.")
        project = validate_project(json.loads(raw))
        response, pdf = compile_tex(project)
    except FileNotFoundError:
        if not job.exists():
            logger.warning("Build %s was canceled", job.name)
            return
        logger.error("Build %s could not run: the Tectonic executable is unavailable", job.name)
        response, pdf = {"ok": False, "log": "The Tectonic executable is unavailable."}, None
    except (ValueError, RecursionError, subprocess.SubprocessError, OSError):
        logger.exception("Build %s could not be read or built", job.name)
        response, pdf = {"ok": False, "log": "The compiler could not read or build this project."}, None
    try:
        if pdf is not None:
            atomic_bytes(job / "result.pdf", pdf)
        atomic_json(job / "result.json", response)
    except FileNotFoundError:
        # A canceled/timed-out request may already have been removed.
        logger.warning("Build %s was canceled", job.name)
        return
    log_result(job.name, response, pdf, time.monotonic() - started)


def main():
    logging.basicConfig(format=LOG_FORMAT, level=log_level())
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_PDF, MAX_PDF))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    logger.info("HomeTeX compiler waiting for work")
    while True:
        for job in SPOOL.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}", job.name) and job.is_dir():
                run_job(job)
        time.sleep(0.15)


if __name__ == "__main__":
    main()
