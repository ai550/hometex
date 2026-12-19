import json
import os
import re
from uuid import uuid4

MAX_REQUEST = 256 * 1024
MAX_PDF = 8 * 1024 * 1024
MAX_LOG = 24 * 1024
MAX_FILES = 24
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}")
IDENT = re.compile(r"[a-z][a-z0-9-]{0,39}")
# Both services log to the container's output in this format; `docker compose logs` shows it.
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def log_level():
    level = os.environ.get("HOMETEX_LOG_LEVEL", "").strip().upper() or "INFO"
    if level not in LOG_LEVELS:
        raise ValueError(f"HOMETEX_LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}, not {level!r}.")
    return level


def atomic_bytes(path, data):
    temp = path.with_name(f".{uuid4().hex}.tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def atomic_json(path, data):
    atomic_bytes(path, json.dumps(data, ensure_ascii=False).encode())


def validate_project(project):
    if not isinstance(project, dict):
        raise ValueError("Expected a project object.")
    revision, files, folders = (project.get(k) for k in ("revision", "files", "folders"))
    if (
        type(revision) is not int
        or revision < 0
        or not isinstance(files, list)
        or not 0 < len(files) <= MAX_FILES
        or not isinstance(folders, list)
        or len(folders) > MAX_FILES
    ):
        raise ValueError("Invalid revision or project size (1–24 files, up to 24 folders).")
    ids, folder_ids, paths, clean_folders, clean_files = set(), set(), set(), [], []

    def validate_entry(entry):
        if not isinstance(entry, dict):
            raise ValueError("Invalid project entry.")
        i, name = entry.get("id"), entry.get("name")
        if not isinstance(i, str) or not IDENT.fullmatch(i) or i in ids:
            raise ValueError("Invalid or duplicate project entry ID.")
        if not isinstance(name, str) or not NAME.fullmatch(name) or name.endswith((" ", ".")):
            raise ValueError("Names must be 1–80 letters, numbers, spaces, dots, hyphens or underscores.")
        ids.add(i)
        return i, name

    for entry in folders:
        i, name = validate_entry(entry)
        path = (None, name.lower())
        if path in paths:
            raise ValueError("Duplicate entry name.")
        paths.add(path)
        folder_ids.add(i)
        clean_folders.append(dict(id=i, name=name, expanded=bool(entry.get("expanded"))))
    for entry in files:
        i, name = validate_entry(entry)
        folder, source = entry.get("folderId"), entry.get("source")
        if (
            (folder is not None and (not isinstance(folder, str) or folder not in folder_ids))
            or not isinstance(source, str)
            or "\x00" in source
        ):
            raise ValueError("Invalid folder or text file.")
        path = (folder, name.lower())
        if path in paths:
            raise ValueError("Duplicate entry name.")
        paths.add(path)
        clean_files.append(dict(id=i, name=name, source=source, **({"folderId": folder} if folder else {})))
    main = clean_files[0]
    if main["id"] != "main" or main.get("folderId") or not main["name"].lower().endswith(".tex"):
        raise ValueError("The first root file must be the main TeX document.")
    normalized = dict(revision=revision, files=clean_files, folders=clean_folders)
    if len(json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > MAX_REQUEST:
        raise ValueError("The project exceeds the 256 KiB text limit.")
    return normalized
