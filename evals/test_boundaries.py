"""Regression tests for byte cursors, safe process limits and test receipts."""

import sys
import tempfile
import unittest
from pathlib import Path

from test_guardrail_cli import EXEC, PROC, READ, ROOT, run_script


class Boundaries(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_long_line_cursor_and_wider_repeat(self):
        path = self.root / "mixed.txt"
        path.write_bytes(b"z" * 65535 + b"\r\nabcdef\r" + b"b\n" * 100000 + b"end")
        args = (READ, "--cache", self.root / "cache", "read", path)
        first = run_script(*args, "--bytes", 10)
        self.assertIn("lines=1-1/100003 cursor=1:10", first.stdout)
        wider = run_script(*args, "--bytes", 12)
        self.assertTrue(wider.stdout.endswith("z" * 12 + "\n"), wider.stdout)
        middle = run_script(*args, "--byte-offset", 65534, "--bytes", 5)
        self.assertIn("cursor=2:2", middle.stdout)
        self.assertTrue(middle.stdout.endswith("z\nab\n"), middle.stdout)
        tail = run_script(*args, "--start", 100003)
        self.assertIn("cursor=END", tail.stdout)
        self.assertTrue(tail.stdout.endswith("end\n"))
        for offset in (-1, 65538):
            self.assertEqual(run_script(*args, "--byte-offset", offset).returncode, 4)

    def test_thai_cursor_stays_on_a_character_boundary(self):
        path = self.root / "thai.txt"
        path.write_text("ไทย", encoding="utf-8")
        args = (READ, "--cache", self.root / "cache", "read", path)
        first = run_script(*args, "--bytes", 5)
        self.assertIn("cursor=1:3", first.stdout)
        self.assertTrue(first.stdout.endswith("ไ\n"), first.stdout)
        self.assertTrue(run_script(*args, "--byte-offset", 3).stdout.endswith("ทย\n"))
        self.assertEqual(run_script(*args, "--bytes", 1).returncode, 4)

    def test_refuse_unsafe_name_and_timeouts(self):
        state = self.root / "state"
        for tool in (EXEC, PROC):
            prefix = (tool, "--state", state)
            for timeout in ("0", "-1", "inf", "nan"):
                action = ["cleanup-orphans"] if tool == PROC else []
                command = [] if tool == PROC else ["--", sys.executable, "--version"]
                self.assertEqual(run_script(*prefix, *action, "--timeout", timeout, *command).returncode, 4)
        for name in ("", "../outside", "a\\b"):
            result = run_script(PROC, "--state", state, "start", "--name", name, "--", sys.executable, "--version")
            self.assertEqual(result.returncode, 4)
        self.assertFalse(state.exists())

    def test_real_project_checks(self):
        args = (EXEC, "--state", self.root / "run.json", "--cwd", ROOT, "--verify", "--",
                sys.executable, "-B", "-m", "unittest", "discover", "-s", "evals")
        passed = run_script(*args, "-p", "test_routes.py")
        self.assertEqual(passed.returncode, 0, passed.stdout)
        self.assertIn("verification=PASS\n", passed.stdout)
        failed = run_script(*args, "-s", "nonexistent-test-root")
        self.assertNotEqual(failed.returncode, 0)
        self.assertNotIn("verification=PASS\n", failed.stdout)
