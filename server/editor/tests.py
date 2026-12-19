import json
import tempfile
import threading
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from common import MAX_REQUEST, validate_project
from editor import spool
from editor.models import File, Folder, Project, Workspace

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
        self.workspace = Workspace.objects.create(owner=self.alice, name="Thesis")
        self.project = Project.objects.create(workspace=self.workspace, name="Draft")

    def as_bob(self):
        bob = APIClient()
        bob.force_authenticate(self.bob)
        return bob

    def content_url(self, project=None):
        return f"/api/projects/{(project or self.project).pk}/content"

    def put(self, project, client=None, target=None):
        return (client or self.client).put(self.content_url(target), project, format="json")

    def content(self, project=None):
        return self.client.get(f"/api/projects/{(project or self.project).pk}").json()["project"]["content"]


class AuthTests(ApiTestCase):
    def test_api_requires_sign_in(self):
        anonymous = APIClient()
        for method, path in [
            ("get", "/api/workspaces"),
            ("post", "/api/workspaces"),
            ("get", f"/api/workspaces/{self.workspace.pk}"),
            ("post", f"/api/workspaces/{self.workspace.pk}/projects"),
            ("get", f"/api/projects/{self.project.pk}"),
            ("delete", f"/api/projects/{self.project.pk}"),
            ("put", self.content_url()),
            ("post", "/api/compile"),
        ]:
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
        self.assertEqual(client.get("/api/workspaces").status_code, 200)
        self.assertEqual(client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(client.get("/api/workspaces").status_code, 401)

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
        self.assertEqual(client.post("/api/workspaces", {"name": "X"}, format="json").status_code, 403)
        token = client.cookies["csrftoken"].value
        response = client.put(self.content_url(), sample(), format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)


class WorkspaceTests(ApiTestCase):
    def create(self, name, client=None):
        return (client or self.client).post("/api/workspaces", {"name": name}, format="json")

    def test_lists_only_the_users_workspaces_with_counts(self):
        Project.objects.create(workspace=self.workspace, name="Slides")
        Workspace.objects.create(owner=self.alice, name="archive")
        Workspace.objects.create(owner=self.bob, name="Bob's")
        workspaces = self.client.get("/api/workspaces").json()["workspaces"]
        self.assertEqual([(w["name"], w["projectCount"]) for w in workspaces], [("archive", 0), ("Thesis", 2)])
        self.assertTrue(workspaces[1]["updatedAt"].endswith("Z"))

    def test_create_trims_and_returns_the_workspace(self):
        response = self.create("  Papers   2027 ")
        self.assertEqual(response.status_code, 201)
        created = Workspace.objects.get(name="Papers 2027")
        self.assertEqual(response.json(), {"id": created.pk, "name": "Papers 2027"})
        self.assertEqual(created.owner, self.alice)

    def test_rejects_bad_and_duplicate_names(self):
        cases = [
            ({"name": "  "}, "Enter a name."),
            ({}, "This field is required."),
            ({"name": 7}, "Enter a name."),
            ({"name": "x" * 81}, "Use at most 80 characters."),
            ({"name": "a\x07b"}, "Remove the control characters from the name."),
            ({"name": "THESIS"}, "A workspace named “THESIS” already exists."),
        ]
        for body, message in cases:
            response = self.client.post("/api/workspaces", body, format="json")
            self.assertEqual(response.status_code, 400, body)
            self.assertEqual(response.json(), {"error": message})
        # Another account may use the same name.
        self.assertEqual(self.create("Thesis", self.as_bob()).status_code, 201)

    def test_detail_lists_projects(self):
        Project.objects.create(workspace=self.workspace, name="appendix")
        response = self.client.get(f"/api/workspaces/{self.workspace.pk}").json()
        self.assertEqual(response["workspace"], {"id": self.workspace.pk, "name": "Thesis"})
        self.assertEqual([project["name"] for project in response["projects"]], ["appendix", "Draft"])

    def test_rename(self):
        Workspace.objects.create(owner=self.alice, name="Taken")
        url = f"/api/workspaces/{self.workspace.pk}"
        self.assertEqual(self.client.patch(url, {"name": "taken"}, format="json").status_code, 400)
        response = self.client.patch(url, {"name": "Dissertation"}, format="json")
        self.assertEqual(response.json(), {"id": self.workspace.pk, "name": "Dissertation"})
        # Changing only the case of its own name is allowed.
        self.assertEqual(self.client.patch(url, {"name": "dissertation"}, format="json").status_code, 200)

    def test_delete_removes_projects_folders_and_files(self):
        self.put(sample())
        response = self.client.delete(f"/api/workspaces/{self.workspace.pk}")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Workspace.objects.filter(pk=self.workspace.pk).exists())
        self.assertEqual((Project.objects.count(), Folder.objects.count(), File.objects.count()), (0, 0, 0))

    def test_other_accounts_get_not_found(self):
        bob = self.as_bob()
        url = f"/api/workspaces/{self.workspace.pk}"
        for response in [
            bob.get(url),
            bob.patch(url, {"name": "Mine"}, format="json"),
            bob.delete(url),
            bob.post(url + "/projects", {"name": "Mine"}, format="json"),
        ]:
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"error": "This workspace no longer exists."})
        self.assertEqual(Workspace.objects.get(pk=self.workspace.pk).name, "Thesis")


class ProjectTests(ApiTestCase):
    def test_create_seeds_a_blank_article_at_revision_one(self):
        url = f"/api/workspaces/{self.workspace.pk}/projects"
        response = self.client.post(url, {"name": "R&D 100% {draft}"}, format="json")
        self.assertEqual(response.status_code, 201)
        created = response.json()
        self.assertEqual(created["name"], "R&D 100% {draft}")
        detail = self.client.get(f"/api/projects/{created['id']}").json()["project"]
        self.assertEqual(detail["workspace"], {"id": self.workspace.pk, "name": "Thesis"})
        content = detail["content"]
        self.assertEqual(content["revision"], 1)
        self.assertEqual(content["folders"], [])
        [main] = content["files"]
        self.assertEqual((main["id"], main["name"]), ("main", "Main.tex"))
        self.assertIn("\\title{R\\&D 100\\% \\{draft\\}}", main["source"])
        self.assertIn("\\maketitle", main["source"])
        self.assertEqual(validate_project(content), content)
        duplicate = self.client.post(url, {"name": "r&d 100% {DRAFT}"}, format="json")
        self.assertEqual(duplicate.json(), {"error": "A project named “r&d 100% {DRAFT}” already exists."})

    def test_project_without_files_has_null_content(self):
        self.assertIsNone(self.content())

    def test_save_load_and_stale_revision(self):
        self.assertEqual(self.put(sample()).json(), {"revision": 1})
        self.assertEqual(self.content(), sample(revision=1))
        stale = self.put(sample(revision=0, source="lost"))
        self.assertEqual(stale.status_code, 409)
        self.assertIn("Another tab saved this project", stale.json()["error"])
        self.assertEqual(self.put(sample(revision=1, source="new")).json(), {"revision": 2})
        self.assertEqual(self.content()["files"][0]["source"], "new")

    def test_saving_updates_the_timestamp(self):
        before = Project.objects.get(pk=self.project.pk).updated_at
        self.put(sample())
        self.assertGreater(Project.objects.get(pk=self.project.pk).updated_at, before)

    def test_projects_in_one_workspace_are_independent(self):
        other = Project.objects.create(workspace=self.workspace, name="Notes")
        self.put(sample(source="draft"))
        self.put(sample(source="notes"), target=other)
        self.assertEqual(self.content()["files"][0]["source"], "draft")
        self.assertEqual(self.content(other)["files"][0]["source"], "notes")

    def test_order_and_root_files_are_kept(self):
        project = sample()
        project["files"].append({"id": "notes", "name": "notes.tex", "source": ""})
        self.put(project)
        files = self.content()["files"]
        self.assertEqual([file["id"] for file in files], ["main", "chapter", "notes"])
        self.assertNotIn("folderId", files[2])

    def test_rename_and_delete(self):
        Project.objects.create(workspace=self.workspace, name="Taken")
        url = f"/api/projects/{self.project.pk}"
        self.assertEqual(self.client.patch(url, {"name": "TAKEN"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"name": "Final"}, format="json").json()["name"], "Final")
        self.put(sample())
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).json(), {"error": "This project no longer exists."})
        self.assertEqual((Folder.objects.count(), File.objects.count()), (0, 0))

    def test_other_accounts_get_not_found(self):
        self.put(sample())
        bob = self.as_bob()
        url = f"/api/projects/{self.project.pk}"
        for response in [
            bob.get(url),
            bob.patch(url, {"name": "Mine"}, format="json"),
            bob.delete(url),
            self.put(sample(revision=1), bob),
        ]:
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"error": "This project no longer exists."})
        self.assertEqual(self.content(), sample(revision=1))

    def test_validation_errors_pass_through(self):
        project = sample()
        project["files"].reverse()
        response = self.put(project)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": "The first root file must be the main TeX document."})
        self.assertIsNone(self.content())

    def test_rejects_non_json_invalid_json_and_oversized_bodies(self):
        url = self.content_url()
        response = self.client.put(url, "revision=0", content_type="application/x-www-form-urlencoded")
        self.assertEqual(response.status_code, 415)
        response = self.client.put(url, "{nope", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        response = self.client.put(url, " " * (MAX_REQUEST + 1), content_type="application/json")
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json(), {"error": "The project exceeds the 256 KiB text limit."})

    def test_unknown_api_path(self):
        for path in ["/api/nothing", "/api/projects/abc", "/api/workspaces/1/files"]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 404, path)
            self.assertEqual(response.json(), {"error": "Not found."})

    def test_security_headers(self):
        response = self.client.get("/api/workspaces")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("script-src 'self';", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])


class LoggingTests(ApiTestCase):
    def sign_in(self, username, password):
        with self.assertLogs("hometex.account", "INFO") as logs:
            response = self.client.post("/api/auth/login", {"username": username, "password": password}, format="json")
        return response, logs.output

    def test_each_request_is_one_line_without_the_query_string(self):
        with self.assertLogs("hometex.request", "INFO") as logs:
            self.client.get("/api/workspaces?token=private")
            self.client.get("/api/no%0Asuch")
        first, second = logs.output
        self.assertRegex(first, r"^INFO:hometex\.request:GET /api/workspaces 200 \d+ms$")
        self.assertRegex(second, r"^INFO:hometex\.request:GET /api/no%0Asuch 404 \d+ms$")

    def test_an_unexpected_error_is_logged_with_its_traceback(self):
        self.client.raise_request_exception = False
        with (
            mock.patch("editor.views.store.workspace_summaries", side_effect=RuntimeError("boom")),
            self.assertLogs("hometex.request", "INFO") as requests,
            self.assertLogs("django.request", "ERROR") as errors,
        ):
            self.assertEqual(self.client.get("/api/workspaces").status_code, 500)
        self.assertIn("GET /api/workspaces 500", requests.output[0])
        self.assertIn("RuntimeError: boom", errors.output[0])

    def test_sign_in_and_out(self):
        self.client = APIClient()
        response, output = self.sign_in("alice", PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(output, ["INFO:hometex.account:alice signed in"])
        with self.assertLogs("hometex.account", "INFO") as logs:
            self.assertEqual(self.client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(logs.output, ["INFO:hometex.account:alice signed out"])

    def test_failed_sign_in_names_only_existing_accounts(self):
        self.client = APIClient()
        _, output = self.sign_in("alice", "wrong-secret")
        self.assertEqual(output, ["WARNING:hometex.account:Failed sign-in for alice"])
        _, output = self.sign_in("typed-my-password-here", "x")
        self.assertEqual(output, ["WARNING:hometex.account:Failed sign-in for an unknown account"])


class SinglePageAppTests(TestCase):
    def test_client_routes_get_index_html_with_security_headers(self):
        static = Path(tempfile.mkdtemp())
        (static / "index.html").write_text("<!doctype html><title>HomeTeX</title>")
        with override_settings(STATIC=static):
            for path in ["/workspaces/3", "/projects/7", "/anything/else"]:
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200, path)
                self.assertEqual(response.content, b"<!doctype html><title>HomeTeX</title>")
                self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")
                self.assertIn("default-src 'self'", response["Content-Security-Policy"])
                self.assertEqual(response["X-Frame-Options"], "DENY")
                self.assertEqual(response["Cache-Control"], "no-store")
            self.assertEqual(self.client.get("/api/nope").json(), {"error": "Not found."})

    def test_without_a_built_client_routes_are_not_found(self):
        with override_settings(STATIC=Path(tempfile.mkdtemp()) / "missing"):
            self.assertEqual(self.client.get("/workspaces/3").status_code, 404)


class MigrationTests(TransactionTestCase):
    def test_each_accounts_project_moves_into_my_workspace(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("editor", "0001_initial")])
        old_apps = executor.loader.project_state([("editor", "0001_initial")]).apps
        user = old_apps.get_model("auth", "User").objects.create(username="carol")
        project = old_apps.get_model("editor", "Project").objects.create(owner_id=user.pk, revision=5)
        folder = old_apps.get_model("editor", "Folder").objects.create(
            project=project, ident="parts", name="Parts", position=0
        )
        old_apps.get_model("editor", "File").objects.create(
            project=project, folder=folder, ident="main", name="Main.tex", source="x", position=0
        )

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

        [workspace] = Workspace.objects.filter(owner_id=user.pk)
        self.assertEqual(workspace.name, "My workspace")
        [moved] = workspace.projects.all()
        self.assertEqual((moved.pk, moved.name, moved.revision), (project.pk, "Main project", 5))
        self.assertEqual([(f.ident, f.folder.ident) for f in moved.files.all()], [("main", "parts")])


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
        with self.assertRaises(spool.ServiceError) as raised, self.assertLogs("hometex.build", "ERROR") as logs:
            spool.compile_project(sample(), wait=0.2)
        self.assertIn("got no answer from the compiler in 0.2 seconds", logs.output[0])
        self.assertEqual(raised.exception.status_code, 504)

    def test_missing_spool(self):
        with (
            override_settings(SPOOL=self.spool / "missing" / "deeper"),
            self.assertLogs("hometex.build", "ERROR") as logs,
        ):
            response = self.client.post("/api/compile", sample(), format="json")
        self.assertIn("FileNotFoundError", logs.output[0])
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
        project = Project.objects.get(workspace__owner__username="hometex")
        self.assertEqual((project.workspace.name, project.name), ("My workspace", "Imported project"))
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
