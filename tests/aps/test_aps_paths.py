# this_file: tests/aps/test_aps_paths.py
"""Private defaults follow the checkout; corpus inputs must be explicit."""

import sqlite3
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from twat_text.aps import books as aps_books


class APSPathTests(unittest.TestCase):
    def test_private_base_defaults_to_cwd_or_env(self):
        script = "from twat_text.aps import books; print(books.BASE)"
        with tempfile.TemporaryDirectory() as temp:
            default = subprocess.run(
                [sys.executable, "-c", script],
                cwd=temp,
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            self.assertEqual(
                Path(default.stdout.strip()).resolve(),
                (Path(temp) / "_private").resolve(),
            )
            import os

            env = dict(os.environ, TWAT_TEXT_APS_BASE=str(Path(temp) / "x"))
            custom = subprocess.run(
                [sys.executable, "-c", script],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            self.assertEqual(custom.stdout.strip(), str(Path(temp) / "x"))

    def test_generation_commands_require_root_before_creating_work(self):
        with tempfile.TemporaryDirectory() as temp:
            for command in ("prepare", "run"):
                work = Path(temp) / command
                result = subprocess.run(
                    [sys.executable, "-m", aps_books.__name__, command, "--work", str(work)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("requires at least one --root", result.stderr)
                self.assertFalse(work.exists())

    def test_status_accepts_explicit_work_without_corpus_root(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                [sys.executable, "-m", aps_books.__name__, "status", "--work", temp],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "{}")

    def test_status_closes_its_database(self):
        # Windows cannot delete or move a work folder while its database is open.
        opened = []
        connect = aps_books.connect
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(aps_books, "connect", lambda work: opened.append(connect(work)) or opened[-1]),
        ):
            aps_books._cli("status", work=Path(temp))
            with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed"):
                opened[0].execute("SELECT 1")

    def test_files_are_read_as_utf8_whatever_the_code_page(self):
        script = (
            "import sys; from pathlib import Path; from twat_text.aps import books, quality\n"
            "quality.policy()\n"
            "books._cli('reconcile-poe', work=Path(sys.argv[1]), poe_reconciliation=Path(sys.argv[2]))"
        )
        strict = [f"-Werror::EncodingWarning:twat_text.aps.{name}" for name in ("books", "quality", "unorouter")]
        with tempfile.TemporaryDirectory() as temp:
            usage = Path(temp) / "usage.json"
            usage.write_text("[]", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "warn_default_encoding",
                    *strict,
                    "-c",
                    script,
                    str(Path(temp) / "work"),
                    str(usage),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
        self.assertNotIn("EncodingWarning", result.stderr)
        self.assertIn("nonempty list of usage records", result.stderr)
