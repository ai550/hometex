import json
import tempfile
import threading
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from common import MAX_REQUEST
from editor import spool
from editor.models import Project

PASSWORD = "correct horse battery staple"


def sample(revision=0, source="\\documentclass{article}\n"):
    return {
        "revision": revision,
        "files": [
            {"id": "main", "name": "Main.tex", "source": source},
            {"id": "chapter", "name": "chapter.tex", "source": "Hello.\n", "folderId": "parts"},
        ],
        "folders": [{"id": "parts", "name": "Parts", "expanded": True}],
    }


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ApiTestCase(TestCase):
    def setUp(self):
        cache.clear()
        users = get_user_model()
        self.alice = users.objects.create_user("alice", password=PASSWORD)
        self.bob = users.objects.create_user("bob", password=PASSWORD)
        self.client = APIClient()
        self.client.force_authenticate(self.alice)

    def put(self, project, client=None):
        return (client or self.client).put("/api/project", project, format="json")


class AuthTests(ApiTestCase):
    def test_api_requires_sign_in(self):
        anonymous = APIClient()
        for method, path in [("get", "/api/project"), ("put", "/api/project"), ("post", "/api/compile")]:
            response = getattr(anonymous, method)(path, {}, format="json")
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(response.json(), {"error": "Sign in to continue."})

    def test_session_reports_user_and_sets_csrf_cookie(self):
        anonymous = APIClient()
        response = anonymous.get("/api/auth/session")
        self.assertEqual(response.json(), {"user": None})
        self.assertIn("csrftoken", response.cookies)
        self.assertEqual(self.client.get("/api/auth/session").json(), {"user": {"username": "alice"}})

    def test_login_and_logout(self):
        client = APIClient()
        wrong = client.post("/api/auth/login", {"username": "alice", "password": "nope"}, format="json")
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.json(), {"error": "Wrong username or password."})
        ok = client.post("/api/auth/login", {"username": "alice", "password": PASSWORD}, format="json")
        self.assertEqual(ok.json(), {"user": {"username": "alice"}})
        self.assertEqual(client.get("/api/project").status_code, 200)
        self.assertEqual(client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(client.get("/api/project").status_code, 401)

    def test_login_is_throttled(self):
        client = APIClient()
        for _ in range(5):
            client.post("/api/auth/login", {"username": "alice", "password": "nope"}, format="json")
        response = client.post("/api/auth/login", {"username": "alice", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Too many sign-in attempts", response.json()["error"])

    def test_csrf_is_enforced(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.post("/api/auth/login", {"username": "alice", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertIn("error", response.json())
        token = client.get("/api/auth/session").cookies["csrftoken"].value
        response = client.post(
            "/api/auth/login", {"username": "alice", "password": PASSWORD}, format="json", HTTP_X_CSRFTOKEN=token
        )
        self.assertEqual(response.status_code, 200)
        # A signed-in session still needs the token for writes.
        self.assertEqual(self.put(sample(), client).status_code, 403)
        token = client.cookies["csrftoken"].value
        response = client.put("/api/project", sample(), format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)


class ProjectTests(ApiTestCase):
    def test_empty_project_is_null(self):
        self.assertEqual(self.client.get("/api/project").json(), {"project": None})

    def test_save_load_and_stale_revision(self):
        self.assertEqual(self.put(sample()).json(), {"revision": 1})
        self.assertEqual(self.client.get("/api/project").json(), {"project": sample(revision=1)})
        stale = self.put(sample(revision=0, source="lost"))
        self.assertEqual(stale.status_code, 409)
        self.assertIn("Another tab saved this project", stale.json()["error"])
        self.assertEqual(self.put(sample(revision=1, source="new")).json(), {"revision": 2})
        saved = self.client.get("/api/project").json()["project"]
        self.assertEqual(saved["files"][0]["source"], "new")

    def test_order_and_root_files_are_kept(self):
        project = sample()
        project["files"].append({"id": "notes", "name": "notes.tex", "source": ""})
        self.put(project)
        files = self.client.get("/api/project").json()["project"]["files"]
        self.assertEqual([file["id"] for file in files], ["main", "chapter", "notes"])
        self.assertNotIn("folderId", files[2])

    def test_projects_are_per_user(self):
        self.put(sample())
        bob = APIClient()
        bob.force_authenticate(self.bob)
        self.assertEqual(bob.get("/api/project").json(), {"project": None})
        self.assertEqual(self.put(sample(), bob).json(), {"revision": 1})
        self.assertEqual(Project.objects.count(), 2)

    def test_validation_errors_pass_through(self):
        project = sample()
        project["files"].reverse()
        response = self.put(project)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": "The first root file must be the main TeX document."})
        self.assertEqual(self.client.get("/api/project").json(), {"project": None})

    def test_rejects_non_json_invalid_json_and_oversized_bodies(self):
        response = self.client.put("/api/project", "revision=0", content_type="application/x-www-form-urlencoded")
        self.assertEqual(response.status_code, 415)
        response = self.client.put("/api/project", "{nope", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        response = self.client.put("/api/project", " " * (MAX_REQUEST + 1), content_type="application/json")
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json(), {"error": "The project exceeds the 256 KiB text limit."})

    def test_unknown_api_path(self):
        response = self.client.get("/api/nothing")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Not found."})

    def test_security_headers(self):
        response = self.client.get("/api/project")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("script-src 'self';", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])


class CompileTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.spool = Path(tempfile.mkdtemp())
        self.settings_override = override_settings(SPOOL=self.spool)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)

    def fake_worker(self, result, pdf=None):
        def work():
            for _ in range(200):
                jobs = [job for job in self.spool.iterdir() if (job / "request.json").is_file()]
                if jobs:
                    if pdf is not None:
                        (jobs[0] / "result.pdf").write_bytes(pdf)
                    (jobs[0] / "result.json").write_text(json.dumps(result))
                    return
                threading.Event().wait(0.02)

        thread = threading.Thread(target=work)
        thread.start()
        self.addCleanup(thread.join)

    def test_successful_build_returns_pdf(self):
        self.fake_worker({"ok": True, "log": "done"}, pdf=b"%PDF-1.5 fake")
        response = self.client.post("/api/compile", sample(), format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "log": "done", "pdf": "JVBERi0xLjUgZmFrZQ=="})
        self.assertEqual(list(self.spool.iterdir()), [])

    def test_failed_build_returns_log(self):
        self.fake_worker({"ok": False, "log": "! Missing \\end"})
        response = self.client.post("/api/compile", sample(), format="json")
        self.assertEqual(response.json(), {"ok": False, "log": "! Missing \\end"})

    def test_invalid_pdf_is_rejected(self):
        self.fake_worker({"ok": True, "log": ""}, pdf=b"not a pdf")
        response = self.client.post("/api/compile", sample(), format="json")
        self.assertEqual(response.status_code, 502)

    def test_busy_and_timeout(self):
        with spool.BUILD_LOCK:
            response = self.client.post("/api/compile", sample(), format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"error": "Another build is running. Try again in a moment."})
        with self.assertRaises(spool.ServiceError) as raised:
            spool.compile_project(sample(), wait=0.2)
        self.assertEqual(raised.exception.status_code, 504)

    def test_missing_spool(self):
        with override_settings(SPOOL=self.spool / "missing" / "deeper"):
            response = self.client.post("/api/compile", sample(), format="json")
        self.assertEqual(response.status_code, 503)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BootstrapTests(TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        override = override_settings(DATA=self.data)
        override.enable()
        self.addCleanup(override.disable)

    def bootstrap(self, password="a-password-of-twenty-plus"):
        with mock.patch.dict("os.environ", {"HOMETEX_PASSWORD": password}):
            call_command("bootstrap", stdout=StringIO(), stderr=StringIO())

    def test_creates_first_account_once(self):
        self.bootstrap()
        user = get_user_model().objects.get()
        self.assertEqual(user.username, "hometex")
        self.assertTrue(user.check_password("a-password-of-twenty-plus"))
        self.bootstrap(password="a-different-password-entirely")
        self.assertTrue(get_user_model().objects.get().check_password("a-password-of-twenty-plus"))

    def test_requires_a_long_password_for_the_first_account(self):
        with self.assertRaises(CommandError):
            self.bootstrap(password="short")
        self.assertFalse(get_user_model().objects.exists())

    def test_imports_legacy_project_once(self):
        (self.data / "project.json").write_text(json.dumps(sample(revision=7)))
        self.bootstrap()
        project = get_user_model().objects.get().project
        self.assertEqual(project.revision, 7)
        self.assertEqual([f.ident for f in project.files.all()], ["main", "chapter"])
        self.assertFalse((self.data / "project.json").exists())
        self.assertTrue((self.data / "project.json.imported").exists())
        self.bootstrap()
        self.assertEqual(project.files.count(), 2)

    def test_rejects_invalid_legacy_project(self):
        (self.data / "project.json").write_text('{"revision": 0, "files": []}')
        with self.assertRaises(CommandError):
            self.bootstrap()
        self.assertTrue((self.data / "project.json").exists())
