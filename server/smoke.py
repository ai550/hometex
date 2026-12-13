"""Run against a disposable HomeTeX instance. Overwrites its saved test workspace."""

import base64
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("HOMETEX_TEST_URL", "http://127.0.0.1:18787")
PASSWORD = os.environ["HOMETEX_PASSWORD"]
AUTH = "Basic " + base64.b64encode(f"hometex:{PASSWORD}".encode()).decode()
SOURCE = "\\documentclass{article}\n\\begin{document}\n\\input{greeting}\n\\end{document}\n"


def request(path, method="GET", body=None, auth=True, expected=200):
    headers = {"Authorization": AUTH} if auth else {}
    payload = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=payload, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=45) as res:
            assert res.status == expected, (res.status, path)
            return json.loads(res.read())
    except urllib.error.HTTPError as exc:
        if exc.code != expected:
            raise AssertionError((path, exc.code, exc.read().decode(errors="replace"))) from exc
        content = exc.read()
        return json.loads(content) if content else None


def main():
    request("/api/project", auth=False, expected=401)
    previous = request("/api/project")["project"]
    if "--check-persisted" in sys.argv:
        assert previous is not None
        assert previous["files"][0]["source"] == SOURCE
        assert previous["files"][1]["source"] == "HomeTeX integration smoke test.\n"
        print("Workspace contents survived restart.")
        return
    assert previous is None, "Refusing to run against a nonempty workspace."
    project = {
        "revision": 0,
        "files": [
            {"id": "main", "name": "Main.tex", "source": SOURCE},
            {"id": "greeting", "name": "greeting.tex", "source": "HomeTeX integration smoke test.\n"},
        ],
        "folders": [],
    }
    save = request("/api/project", method="PUT", body=project)
    assert save["revision"] == 1, save
    request("/api/project", method="PUT", body=project, expected=409)
    project["revision"] = 1
    assert request("/api/project")["project"] == project
    result = request("/api/compile", method="POST", body=project)
    assert result["ok"], result.get("log")
    assert base64.b64decode(result["pdf"]).startswith(b"%PDF-")
    assert "greeting.tex" in result["log"]
    broken = {
        **project,
        "files": [
            {"id": "main", "name": "Main.tex", "source": "\\documentclass{article}\n\\begin{document}\nMissing end.\n"}
        ],
    }
    failure = request("/api/compile", method="POST", body=broken)
    assert not failure["ok"] and failure["log"] and "pdf" not in failure, failure
    assert request("/api/project")["project"] == project
    print("Authentication, save/load, stale revision, real PDF and failed-build logs passed.")


if __name__ == "__main__":
    main()
