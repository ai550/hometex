import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import MAX_FILES, MAX_REQUEST, atomic_json, log_level, validate_project


def project(files=None, folders=None, revision=0):
    return {
        "revision": revision,
        "files": files if files is not None else [{"id": "main", "name": "Main.tex", "source": "x"}],
        "folders": folders if folders is not None else [],
    }


def main_file(**extra):
    return {"id": "main", "name": "Main.tex", "source": "\\documentclass{article}", **extra}


class ValidateProjectTests(unittest.TestCase):
    def assertRejected(self, value, message=None):
        with self.assertRaises(ValueError) as caught:
            validate_project(value)
        if message:
            self.assertIn(message, str(caught.exception))

    def test_accepts_and_normalizes_a_project(self):
        result = validate_project(
            project(
                files=[
                    main_file(extra="dropped"),
                    {"id": "notes", "name": "notes.tex", "source": "", "folderId": "assets"},
                ],
                folders=[{"id": "assets", "name": "Assets", "expanded": 1, "extra": "dropped"}],
                revision=3,
            )
        )
        self.assertEqual(
            result,
            {
                "revision": 3,
                "files": [
                    main_file(),
                    {"id": "notes", "name": "notes.tex", "source": "", "folderId": "assets"},
                ],
                "folders": [{"id": "assets", "name": "Assets", "expanded": True}],
            },
        )

    def test_rejects_non_objects_and_bad_revisions(self):
        self.assertRejected([], "Expected a project object")
        for revision in (-1, True, 1.0, "1", None):
            with self.subTest(revision=revision):
                self.assertRejected(project(revision=revision), "Invalid revision")

    def test_enforces_file_and_folder_counts(self):
        self.assertRejected(project(files=[]), "Invalid revision or project size")
        files = [main_file()] + [{"id": f"f{i}", "name": f"f{i}.tex", "source": ""} for i in range(MAX_FILES)]
        self.assertRejected(project(files=files), "Invalid revision or project size")
        self.assertEqual(len(validate_project(project(files=files[:MAX_FILES]))["files"]), MAX_FILES)
        folders = [{"id": f"d{i}", "name": f"d{i}"} for i in range(MAX_FILES + 1)]
        self.assertRejected(project(folders=folders), "Invalid revision or project size")

    def test_rejects_unsafe_names(self):
        for name in ("../escape.tex", "a/b.tex", ".hidden", "trailing.", "trailing ", "", "x" * 81, "bad\x00.tex"):
            with self.subTest(name=name):
                files = [main_file(), {"id": "other", "name": name, "source": ""}]
                self.assertRejected(project(files=files), "Names must be")

    def test_rejects_bad_and_duplicate_ids(self):
        for entry_id in ("Upper", "1start", "has_underscore", "x" * 41, 7):
            with self.subTest(entry_id=entry_id):
                files = [main_file(), {"id": entry_id, "name": "b.tex", "source": ""}]
                self.assertRejected(project(files=files), "entry ID")
        files = [main_file(), {"id": "main", "name": "b.tex", "source": ""}]
        self.assertRejected(project(files=files), "duplicate project entry ID")

    def test_rejects_duplicate_names_case_insensitively(self):
        files = [main_file(), {"id": "other", "name": "MAIN.TEX", "source": ""}]
        self.assertRejected(project(files=files), "Duplicate entry name")
        folders = [{"id": "assets", "name": "Main.tex"}]
        self.assertRejected(project(folders=folders), "Duplicate entry name")

    def test_allows_the_same_name_in_different_folders(self):
        files = [main_file(), {"id": "nested", "name": "Main.tex", "source": "", "folderId": "assets"}]
        validate_project(project(files=files, folders=[{"id": "assets", "name": "Assets"}]))

    def test_rejects_unknown_folders_and_bad_sources(self):
        files = [main_file(), {"id": "orphan", "name": "o.tex", "source": "", "folderId": "missing"}]
        self.assertRejected(project(files=files), "Invalid folder or text file")
        for source in (None, 1, "nul\x00byte"):
            with self.subTest(source=source):
                self.assertRejected(project(files=[main_file(source=source)]), "Invalid folder or text file")

    def test_requires_main_tex_first_at_the_root(self):
        self.assertRejected(project(files=[{"id": "other", "name": "Main.tex", "source": ""}]), "main TeX")
        self.assertRejected(project(files=[{"id": "main", "name": "Main.md", "source": ""}]), "main TeX")
        files = [main_file(folderId="assets")]
        self.assertRejected(project(files=files, folders=[{"id": "assets", "name": "Assets"}]), "main TeX")

    def test_enforces_the_text_size_limit(self):
        self.assertRejected(project(files=[main_file(source="x" * MAX_REQUEST)]), "256 KiB")
        # Non-ASCII text counts in UTF-8 bytes, not characters.
        self.assertRejected(project(files=[main_file(source="é" * (MAX_REQUEST // 2))]), "256 KiB")


class AtomicJsonTests(unittest.TestCase):
    def test_replaces_the_file_and_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            atomic_json(path, {"a": 1})
            atomic_json(path, {"text": "ü"})
            self.assertEqual(json.loads(path.read_bytes()), {"text": "ü"})
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["project.json"])


class LogLevelTests(unittest.TestCase):
    def level(self, value):
        with mock.patch.dict(os.environ, {"HOMETEX_LOG_LEVEL": value}):
            return log_level()

    def test_defaults_to_info_and_ignores_case(self):
        self.assertEqual(self.level(""), "INFO")
        self.assertEqual(self.level("warning"), "WARNING")

    def test_rejects_an_unknown_level(self):
        with self.assertRaisesRegex(ValueError, "HOMETEX_LOG_LEVEL must be one of"):
            self.level("loud")


if __name__ == "__main__":
    unittest.main()
