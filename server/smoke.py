"""Run against a disposable HomeTeX instance. Overwrites the test account's saved workspace."""

import base64
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("HOMETEX_TEST_URL", "http://127.0.0.1:18787")
USERNAME = os.environ.get("HOMETEX_TEST_USER", "hometex")
PASSWORD = os.environ["HOMETEX_PASSWORD"]
SOURCE = "\\documentclass{article}\n\\begin{document}\n\\input{greeting}\n\\end{document}\n"


class Session:
    """A browser-like client: cookies, plus the CSRF token echoed in a header on writes."""

    def __init__(self):
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def csrf_token(self):
        return next((cookie.value for cookie in self.cookies if cookie.name == "csrftoken"), "")

    def request(self, path, method="GET", body=None, expected=200):
        headers = {}
        payload = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body).encode()
        if method != "GET":
            headers["X-CSRFToken"] = self.csrf_token()
        req = urllib.request.Request(BASE + path, data=payload, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=45) as res:
                assert res.status == expected, (res.status, path)
                content = res.read()
                return json.loads(content) if content else None
        except urllib.error.HTTPError as exc:
            if exc.code != expected:
                raise AssertionError((path, exc.code, exc.read().decode(errors="replace"))) from exc
            content = exc.read()
            return json.loads(content) if content else None

    def sign_in(self, password=PASSWORD, expected=200):
        assert self.request("/api/auth/session")["user"] is None
        return self.request("/api/auth/login", "POST", {"username": USERNAME, "password": password}, expected=expected)


WORKSPACE = "Smoke test workspace"
PROJECT = "Smoke test project"


def find(items, name):
    return next((item for item in items if item["name"] == name), None)


def main():
    anonymous = Session()
    anonymous.request("/api/workspaces", expected=401)
    assert "error" in anonymous.sign_in(password=PASSWORD + "-wrong", expected=400)
    session = Session()
    assert session.sign_in()["user"] == {"username": USERNAME}
    workspace = find(session.request("/api/workspaces")["workspaces"], WORKSPACE)
    if "--check-persisted" in sys.argv:
        assert workspace is not None and workspace["projectCount"] == 1, workspace
        listed = find(session.request(f"/api/workspaces/{workspace['id']}")["projects"], PROJECT)
        content = session.request(f"/api/projects/{listed['id']}")["project"]["content"]
        assert content["files"][0]["source"] == SOURCE
        assert content["files"][1]["source"] == "HomeTeX integration smoke test.\n"
        print("Workspace contents survived restart.")
        return
    assert workspace is None, "Refusing to run against an account that already has the smoke test workspace."

    workspace = session.request("/api/workspaces", method="POST", body={"name": WORKSPACE}, expected=201)
    session.request("/api/workspaces", method="POST", body={"name": WORKSPACE.upper()}, expected=400)
    projects = f"/api/workspaces/{workspace['id']}/projects"
    created = session.request(projects, method="POST", body={"name": "Scratch"}, expected=201)
    renamed = session.request(f"/api/projects/{created['id']}", method="PATCH", body={"name": PROJECT})
    assert renamed["name"] == PROJECT, renamed
    detail = session.request(f"/api/projects/{created['id']}")["project"]
    assert detail["workspace"] == {"id": workspace["id"], "name": WORKSPACE}, detail
    assert detail["content"]["revision"] == 1 and "\\maketitle" in detail["content"]["files"][0]["source"]
    throwaway = session.request(projects, method="POST", body={"name": "Throwaway"}, expected=201)
    session.request(f"/api/projects/{throwaway['id']}", method="DELETE", expected=204)
    session.request(f"/api/projects/{throwaway['id']}", expected=404)

    content_url = f"/api/projects/{created['id']}/content"
    project = {
        "revision": 1,
        "files": [
            {"id": "main", "name": "Main.tex", "source": SOURCE},
            {"id": "greeting", "name": "greeting.tex", "source": "HomeTeX integration smoke test.\n"},
        ],
        "folders": [],
    }
    save = session.request(content_url, method="PUT", body=project)
    assert save["revision"] == 2, save
    session.request(content_url, method="PUT", body=project, expected=409)
    project["revision"] = 2
    assert session.request(f"/api/projects/{created['id']}")["project"]["content"] == project
    result = session.request("/api/compile", method="POST", body=project)
    assert result["ok"], result.get("log")
    assert base64.b64decode(result["pdf"]).startswith(b"%PDF-")
    assert "(greeting" in result["log"], result["log"]
    broken = {
        **project,
        "files": [
            {"id": "main", "name": "Main.tex", "source": "\\documentclass{article}\n\\begin{document}\nMissing end.\n"}
        ],
    }
    failure = session.request("/api/compile", method="POST", body=broken)
    assert not failure["ok"] and failure["log"] and "pdf" not in failure, failure
    assert session.request(f"/api/projects/{created['id']}")["project"]["content"] == project
    session.request("/api/auth/logout", method="POST")
    session.request("/api/workspaces", expected=401)
    print("Sign-in, workspaces, projects, save/load, stale revision, real PDF, failed-build logs and sign-out passed.")


if __name__ == "__main__":
    main()
