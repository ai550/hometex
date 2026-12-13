import base64
import hmac
import json
import os
import shutil
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from common import MAX_PDF, MAX_REQUEST, atomic_json, validate_project

SPOOL = Path(os.environ.get("HOMETEX_SPOOL", "/spool"))
DATA = Path(os.environ.get("HOMETEX_DATA", "/data"))
STATIC = os.environ.get("HOMETEX_STATIC", "/app/static")
PASSWORD = os.environ.get("HOMETEX_PASSWORD", "")
PROJECT = DATA / "project.json"
PROJECT_LOCK = threading.Lock()
BUILD_LOCK = threading.Lock()
BUILD_WAIT = 35
EXPECTED_AUTH = "Basic " + base64.b64encode(f"hometex:{PASSWORD}".encode()).decode()


class InputError(Exception):
    def __init__(self, detail, status=400):
        self.detail, self.status = detail, status


class Server(ThreadingHTTPServer):
    slots = threading.BoundedSemaphore(16)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(SimpleHTTPRequestHandler):
    server_version = "HomeTeX"
    sys_version = ""

    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-src 'self' blob:; img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def authenticated(self):
        value = self.headers.get("Authorization", "").encode("utf-8")
        if hmac.compare_digest(value, EXPECTED_AUTH.encode("ascii")):
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="HomeTeX"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def reply(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.authenticated():
            return
        if self.path == "/api/project":
            with PROJECT_LOCK:
                project = json.loads(PROJECT.read_bytes()) if PROJECT.exists() else None
            self.reply(200, {"project": project})
        elif self.path.startswith("/api/"):
            self.reply(404, {"error": "Not found."})
        else:
            super().do_GET()

    def do_HEAD(self):
        if self.authenticated():
            super().do_HEAD()

    def read_project(self):
        if (
            self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}
            or self.headers.get("Content-Type", "").split(";", 1)[0] != "application/json"
        ):
            raise InputError("Send a same-origin JSON request.", 415)
        lengths = self.headers.get_all("Content-Length") or []
        if (
            self.headers.get("Transfer-Encoding")
            or len(lengths) != 1
            or not lengths[0].isdecimal()
            or len(lengths[0]) > 8
        ):
            raise InputError("A valid content length is required.", 411)
        length = int(lengths[0])
        if not 0 < length <= MAX_REQUEST:
            raise InputError("The project exceeds the 256 KiB text limit.", 413)
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise InputError("Incomplete request.")
            return validate_project(json.loads(raw))
        except (ValueError, UnicodeError, RecursionError) as error:
            raise InputError(
                str(error)
                if isinstance(error, ValueError) and not isinstance(error, (json.JSONDecodeError, UnicodeError))
                else "Invalid JSON project."
            ) from error
        except TimeoutError as error:
            raise InputError("Request timed out.", 408) from error

    def do_PUT(self):
        if not self.authenticated():
            return
        if self.path != "/api/project":
            self.reply(404, {"error": "Not found."})
            return
        try:
            project = self.read_project()
            with PROJECT_LOCK:
                revision = json.loads(PROJECT.read_bytes())["revision"] if PROJECT.exists() else 0
                if project["revision"] != revision:
                    raise InputError("Another tab saved this project. Copy any unsaved edits before reloading.", 409)
                project["revision"] = revision + 1
                atomic_json(PROJECT, project)
            self.reply(200, {"revision": project["revision"]})
        except InputError as error:
            self.reply(error.status, {"error": error.detail})
        except OSError:
            self.reply(503, {"error": "Could not save the project on this server."})

    def do_POST(self):
        if not self.authenticated():
            return
        if self.path != "/api/compile":
            self.reply(404, {"error": "Not found."})
            return
        try:
            project = self.read_project()
            if not BUILD_LOCK.acquire(blocking=False):
                raise InputError("Another build is running. Try again in a moment.", 409)
            try:
                result = compile_project(project)
            finally:
                BUILD_LOCK.release()
            self.reply(200, result)
        except InputError as error:
            self.reply(error.status, {"error": error.detail})
        except OSError:
            self.reply(503, {"error": "Could not reach the compiler spool."})


def compile_project(project):
    job = SPOOL / uuid4().hex
    job.mkdir()
    try:
        atomic_json(job / "request.json", project)
        result_file = job / "result.json"
        deadline = time.monotonic() + BUILD_WAIT
        while time.monotonic() < deadline:
            if result_file.is_file():
                result = json.loads(result_file.read_bytes())
                if result.get("ok"):
                    with (job / "result.pdf").open("rb") as pdf:
                        data = pdf.read(MAX_PDF + 1)
                    if len(data) > MAX_PDF or not data.startswith(b"%PDF-"):
                        raise InputError("The compiler did not produce a valid preview.", 502)
                    result["pdf"] = base64.b64encode(data).decode("ascii")
                return result
            time.sleep(0.15)
        raise InputError("The compiler did not respond in time. Check the compiler service.", 504)
    finally:
        shutil.rmtree(job, ignore_errors=True)


def main():
    if len(PASSWORD) < 20:
        raise SystemExit("Set HOMETEX_PASSWORD to at least 20 characters.")
    SPOOL.mkdir(exist_ok=True)
    DATA.mkdir(exist_ok=True)
    with Server(("0.0.0.0", int(os.environ.get("HOMETEX_PORT", "8000"))), partial(Handler, directory=STATIC)) as server:
        print("HomeTeX serving", flush=True)
        server.serve_forever(poll_interval=0.25)


if __name__ == "__main__":
    main()
