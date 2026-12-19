"""Hands a project to the compiler worker through the shared spool directory and waits for the result."""

import base64
import json
import logging
import shutil
import threading
import time
from uuid import uuid4

from django.conf import settings

from common import MAX_PDF, atomic_json

from .exceptions import Conflict, ServiceError

logger = logging.getLogger("hometex.build")

BUILD_LOCK = threading.Lock()
BUILD_WAIT = 35


def compile_project(project, wait=BUILD_WAIT):
    if not BUILD_LOCK.acquire(blocking=False):
        raise Conflict("Another build is running. Try again in a moment.")
    try:
        return run_job(project, wait)
    except OSError as error:
        logger.exception("Could not reach the compiler spool")
        raise ServiceError("Could not reach the compiler spool.", 503) from error
    finally:
        BUILD_LOCK.release()


def run_job(project, wait):
    job = settings.SPOOL / uuid4().hex
    job.mkdir()
    try:
        atomic_json(job / "request.json", project)
        result_file = job / "result.json"
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if result_file.is_file():
                result = json.loads(result_file.read_bytes())
                if result.get("ok"):
                    with (job / "result.pdf").open("rb") as pdf:
                        data = pdf.read(MAX_PDF + 1)
                    if len(data) > MAX_PDF or not data.startswith(b"%PDF-"):
                        logger.error("Build %s returned an invalid or oversized PDF", job.name)
                        raise ServiceError("The compiler did not produce a valid preview.", 502)
                    result["pdf"] = base64.b64encode(data).decode("ascii")
                return result
            time.sleep(0.15)
        logger.error("Build %s got no answer from the compiler in %s seconds", job.name, wait)
        raise ServiceError("The compiler did not respond in time. Check the compiler service.", 504)
    finally:
        shutil.rmtree(job, ignore_errors=True)
