import json
import os
import re
import resource
import subprocess
import tempfile
import time
from pathlib import Path

from common import MAX_LOG, MAX_PDF, MAX_REQUEST, atomic_bytes, atomic_json, validate_project

SPOOL = Path(os.environ.get("HOMETEX_SPOOL", "/spool"))
WORK = Path(os.environ.get("HOMETEX_WORK", "/tmp"))
ENGINE = [
    "pdflatex",
    "-no-shell-escape",
    "-halt-on-error",
    "-file-line-error",
    "-interaction=nonstopmode",
    "-jobname=hometex-build",
]


def compile_tex(project):
    with tempfile.TemporaryDirectory(prefix="hometex-", dir=WORK) as temp:
        work = Path(temp)
        source_path = work / "source"
        source_path.mkdir()
        result_path = work / "result"
        result_path.mkdir()
        folder_names = {folder["id"]: folder["name"] for folder in project["folders"]}
        for folder in folder_names.values():
            (source_path / folder).mkdir()
        for file in project["files"]:
            parent = source_path / folder_names[file["folderId"]] if "folderId" in file else source_path
            (parent / file["name"]).write_text(file["source"], encoding="utf-8")
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(work),
            "TMPDIR": str(work),
            "TEXMFVAR": str(work / "texmf-var"),
            "TEXMFCONFIG": str(work / "texmf-config"),
            "TEXMFOUTPUT": str(result_path),
            "openin_any": "p",
            "openout_any": "p",
            "shell_escape": "f",
        }
        with (work / "compile.log").open("w+b") as output:
            try:
                # The single worker process applies these limits before launching TeX.
                result = subprocess.run(
                    [*ENGINE, "-output-directory=" + str(result_path), "./" + project["files"][0]["name"]],
                    cwd=source_path,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    timeout=18,
                    check=False,
                )
                status = result.returncode
                fallback = "No PDF produced. HomeTeX currently runs one pdfLaTeX pass."
            except subprocess.TimeoutExpired:
                status, fallback = -1, "The build timed out after 18 seconds."
            output.seek(0, os.SEEK_END)
            length = output.tell()
            output.seek(max(0, length - MAX_LOG))
            log = output.read(MAX_LOG).decode("utf-8", errors="replace").strip()
            if length > MAX_LOG:
                log = "[Earlier output omitted]\n" + log
        pdf_path = result_path / "hometex-build.pdf"
        if status == 0 and pdf_path.is_file():
            with pdf_path.open("rb") as stream:
                pdf = stream.read(MAX_PDF + 1)
            if len(pdf) <= MAX_PDF and pdf.startswith(b"%PDF-"):
                return {"ok": True, "log": log}, pdf
            fallback = "The PDF is invalid or exceeds 8 MiB."
        return {"ok": False, "log": f"{fallback}\n\n{log}".strip()}, None


def run_job(job):
    request = job / "request.json"
    if not request.is_file() or (job / "result.json").exists():
        return
    try:
        with request.open("rb") as source:
            raw = source.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise ValueError("Project exceeds the text limit.")
        project = validate_project(json.loads(raw))
        response, pdf = compile_tex(project)
    except FileNotFoundError:
        if not job.exists():
            return
        response, pdf = {"ok": False, "log": "The pdfLaTeX executable is unavailable."}, None
    except (ValueError, RecursionError, subprocess.SubprocessError, OSError):
        response, pdf = {"ok": False, "log": "The compiler could not read or build this project."}, None
    try:
        if pdf is not None:
            atomic_bytes(job / "result.pdf", pdf)
        atomic_json(job / "result.json", response)
    except FileNotFoundError:
        # A canceled/timed-out request may already have been removed.
        pass


def main():
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_PDF, MAX_PDF))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    print("HomeTeX compiler waiting for work", flush=True)
    while True:
        for job in SPOOL.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}", job.name) and job.is_dir():
                run_job(job)
        time.sleep(0.15)


if __name__ == "__main__":
    main()
