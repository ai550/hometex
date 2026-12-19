import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import worker

MAIN_TEX = r"""\documentclass{article}
\usepackage{amsmath}
\begin{document}
Hello from HomeTeX: $e^{i\pi} + 1 = 0$.
\input{chapters/greeting}
\end{document}
"""
GREETING_TEX = "Greetings from a file in a folder.\n"
BROKEN_TEX = "\\documentclass{article}\n\\begin{document}\n\\undefinedcommand\n\\end{document}\n"
FAKE_PDF = b"%PDF-1.7\n%fake\n"
FAKE_TRANSCRIPT = b"This is XeTeX\n(./Main.tex (./chapters/greeting.tex))\nOutput written on Main.xdv (1 page).\n"


def mock_project(main=MAIN_TEX):
    return {
        "revision": 0,
        "folders": [{"id": "chapters", "name": "chapters", "expanded": True}],
        "files": [
            {"id": "main", "name": "Main.tex", "source": main},
            {"id": "greeting", "name": "greeting.tex", "source": GREETING_TEX, "folderId": "chapters"},
        ],
    }


class WorkDirMixin:
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        patcher = mock.patch.object(worker, "WORK", Path(temp.name))
        patcher.start()
        self.addCleanup(patcher.stop)


class FakeTectonic:
    """Stands in for the Tectonic subprocess: records what it was given and writes an output PDF."""

    def __init__(self, returncode=0, output=b"", pdf=FAKE_PDF, transcript=FAKE_TRANSCRIPT):
        self.returncode, self.output, self.pdf, self.transcript = returncode, output, pdf, transcript
        self.calls = []

    def __call__(self, command, *, cwd, env, stdout, timeout, **kwargs):
        source = Path(cwd)
        self.calls.append(
            {
                "command": command,
                "env": env,
                "timeout": timeout,
                "files": {
                    str(path.relative_to(source)): path.read_text(encoding="utf-8")
                    for path in source.rglob("*")
                    if path.is_file()
                },
            }
        )
        stdout.write(self.output)
        outdir = Path(command[command.index("--outdir") + 1])
        stem = Path(command[-1]).stem
        if self.transcript is not None:
            (outdir / (stem + ".log")).write_bytes(self.transcript)
        if self.pdf is not None:
            (outdir / (stem + ".pdf")).write_bytes(self.pdf)
        return subprocess.CompletedProcess(command, self.returncode)


class CompileWithMockTectonicTests(WorkDirMixin, unittest.TestCase):
    def compile(self, fake, project=None):
        with mock.patch.object(worker.subprocess, "run", fake):
            return worker.compile_tex(project or mock_project())

    def test_runs_tectonic_offline_and_untrusted_on_the_main_file(self):
        fake = FakeTectonic(output=b"warning: Main.tex:4: Underfull \\hbox\n")

        response, pdf = self.compile(fake)

        self.assertTrue(response["ok"])
        self.assertEqual(pdf, FAKE_PDF)
        [call] = fake.calls
        command = call["command"]
        self.assertEqual(command[0], worker.TECTONIC)
        self.assertIn("--untrusted", command)
        self.assertIn("--only-cached", command)
        self.assertEqual(command[-1], "./Main.tex")
        self.assertEqual(call["timeout"], worker.TIMEOUT)
        self.assertEqual(call["env"]["HOME"], str(Path(command[command.index("--outdir") + 1]).parent))

    def test_the_log_holds_the_tex_transcript_then_tectonic_warnings(self):
        response, _ = self.compile(FakeTectonic(output=b"warning: Main.tex:4: Underfull \\hbox\n"))

        self.assertEqual(
            response["log"], FAKE_TRANSCRIPT.decode().strip() + "\n\nwarning: Main.tex:4: Underfull \\hbox"
        )

    def test_writes_the_mock_tex_files_with_their_folders(self):
        fake = FakeTectonic()

        self.compile(fake)

        self.assertEqual(fake.calls[0]["files"], {"Main.tex": MAIN_TEX, "chapters/greeting.tex": GREETING_TEX})

    def test_passes_the_cache_directory_through(self):
        fake = FakeTectonic()
        with mock.patch.dict(worker.os.environ, {"TECTONIC_CACHE_DIR": "/opt/tectonic-cache"}):
            self.compile(fake)
        self.assertEqual(fake.calls[0]["env"]["TECTONIC_CACHE_DIR"], "/opt/tectonic-cache")

    def test_a_tex_error_returns_the_log_and_no_pdf(self):
        fake = FakeTectonic(returncode=1, output=b"error: Main.tex:3: Undefined control sequence\n", pdf=None)

        response, pdf = self.compile(fake, mock_project(BROKEN_TEX))

        self.assertIsNone(pdf)
        self.assertFalse(response["ok"])
        self.assertTrue(response["log"].startswith("No PDF produced."))
        self.assertIn("Undefined control sequence", response["log"])
        self.assertNotIn("This is XeTeX", response["log"])

    def test_rejects_output_that_is_not_a_pdf(self):
        response, pdf = self.compile(FakeTectonic(pdf=b"not a pdf"))

        self.assertIsNone(pdf)
        self.assertIn("missing, invalid or exceeds 8 MiB", response["log"])

    def test_keeps_only_the_end_of_a_long_log(self):
        output = b"x" * (worker.MAX_LOG + 100) + b"\nerror: the end\n"

        response, _ = self.compile(FakeTectonic(returncode=1, output=output, pdf=None, transcript=None))

        self.assertIn("[Earlier output omitted]", response["log"])
        self.assertTrue(response["log"].endswith("error: the end"))

    def test_a_build_that_runs_too_long_times_out(self):
        def hang(command, timeout, **kwargs):
            raise subprocess.TimeoutExpired(command, timeout)

        response, pdf = self.compile(hang)

        self.assertIsNone(pdf)
        self.assertIn(f"timed out after {worker.TIMEOUT} seconds", response["log"])


class RunJobTests(WorkDirMixin, unittest.TestCase):
    def make_job(self, project):
        spool = tempfile.TemporaryDirectory()
        self.addCleanup(spool.cleanup)
        job = Path(spool.name) / ("a" * 32)
        job.mkdir()
        (job / "request.json").write_text(json.dumps(project))
        return job

    def test_writes_the_result_and_pdf_into_the_job(self):
        job = self.make_job(mock_project())

        with mock.patch.object(worker.subprocess, "run", FakeTectonic()):
            worker.run_job(job)

        self.assertTrue(json.loads((job / "result.json").read_text())["ok"])
        self.assertEqual((job / "result.pdf").read_bytes(), FAKE_PDF)

    def run_logged(self, job, fake):
        with mock.patch.object(worker.subprocess, "run", fake), self.assertLogs("hometex.compiler", "INFO") as logs:
            worker.run_job(job)
        return logs.output

    def test_logs_the_start_and_result_of_a_build(self):
        started, finished = self.run_logged(self.make_job(mock_project()), FakeTectonic())

        self.assertEqual(started, f"INFO:hometex.compiler:Build {'a' * 32} started")
        self.assertRegex(finished, rf"^INFO:.*a succeeded in \d+\.\ds \({len(FAKE_PDF)} byte PDF\)$")

    def test_logs_why_a_build_failed_without_the_tex_output(self):
        fake = FakeTectonic(returncode=1, output=b"error: Main.tex:3: private text\n", pdf=None)

        output = self.run_logged(self.make_job(mock_project(BROKEN_TEX)), fake)

        self.assertRegex(output[-1], r"^WARNING:.* failed in \d+\.\ds: No PDF produced\.$")
        self.assertNotIn("private text", "\n".join(output))

    def test_logs_a_timeout(self):
        fake = mock.Mock(side_effect=subprocess.TimeoutExpired("tectonic", worker.TIMEOUT))

        output = self.run_logged(self.make_job(mock_project()), fake)

        self.assertRegex(output[-1], rf"^WARNING:.*: The build timed out after {worker.TIMEOUT} seconds\.$")

    def test_logs_a_build_canceled_while_it_ran(self):
        job = self.make_job(mock_project())
        tectonic = FakeTectonic()

        def cancel(*args, **kwargs):
            shutil.rmtree(job)
            return tectonic(*args, **kwargs)

        output = self.run_logged(job, cancel)

        self.assertEqual(output[-1], f"WARNING:hometex.compiler:Build {'a' * 32} was canceled")

    def test_reports_a_missing_tectonic(self):
        job = self.make_job(mock_project())

        with mock.patch.object(worker.subprocess, "run", side_effect=FileNotFoundError):
            worker.run_job(job)

        result = json.loads((job / "result.json").read_text())
        self.assertEqual(result, {"ok": False, "log": "The Tectonic executable is unavailable."})
        self.assertFalse((job / "result.pdf").exists())


@unittest.skipUnless(shutil.which(worker.TECTONIC), "Tectonic is not installed (it runs in the compiler image)")
class CompileWithRealTectonicTests(WorkDirMixin, unittest.TestCase):
    """Builds the mock .tex project with the real Tectonic, from its offline cache."""

    def test_builds_a_pdf_from_the_mock_tex_files(self):
        response, pdf = worker.compile_tex(mock_project())

        self.assertTrue(response["ok"], response["log"])
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", pdf[-32:])
        self.assertIn("(chapters/greeting", response["log"])

    def test_reports_the_line_of_a_tex_error(self):
        response, pdf = worker.compile_tex(mock_project(BROKEN_TEX))

        self.assertIsNone(pdf)
        self.assertFalse(response["ok"])
        self.assertIn("Main.tex:3", response["log"])
        self.assertIn("Undefined control sequence", response["log"])


if __name__ == "__main__":
    unittest.main()
