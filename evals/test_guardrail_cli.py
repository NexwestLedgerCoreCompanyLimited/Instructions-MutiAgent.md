"""End-to-end smoke tests for every shipped CLI and trigger set."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "process-control/scripts/proc_guard.py"
READ = ROOT / "bounded-read/scripts/smart_read.py"
EXEC = ROOT / "exec-build-test/scripts/run_checked.py"
WEB = ROOT / "web-retrieval/scripts/web_guard.py"
PRE_HOOK = ROOT / "hooks/pre_tool_guard.py"
POST_HOOK = ROOT / "hooks/post_tool_truncate.py"


def run_script(
    script: Path,
    *args: object,
    stdin: str | None = None,
    timeout: float = 15,
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(script), *(str(argument) for argument in args)]
    return subprocess.run(
        command,
        input=stdin,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def last_json(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    line = result.stdout.strip().splitlines()[-1]
    value = json.loads(line)
    if not isinstance(value, dict):
        raise AssertionError(f"expected a JSON object, got {value!r}")
    return value


class ProcessControlSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="proc-eval-")
        self.addCleanup(self.temporary.cleanup)
        self.state = Path(self.temporary.name) / "processes.json"

    def start(
        self, name: str, command: list[str], port: int | None = None
    ) -> subprocess.CompletedProcess[str]:
        args: list[object] = [PROC, "--state", self.state, "start", "--name", name]
        if port is not None:
            args.extend(["--port", port])
        args.extend(["--", *command])
        return run_script(*args)

    def test_lifecycle_readiness_tail_and_stop(self) -> None:
        port = free_port()
        result = self.start(
            "web", [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], port
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            ready = run_script(
                PROC,
                "--state",
                self.state,
                "wait-ready",
                "--name",
                "web",
                "--tcp",
                f"127.0.0.1:{port}",
                "--timeout",
                "5",
            )
            self.assertEqual(ready.returncode, 0, ready.stdout + ready.stderr)
            status = run_script(PROC, "--state", self.state, "status", "--name", "web")
            self.assertEqual(status.returncode, 0)
            self.assertTrue(last_json(status)["alive"])
            tail = run_script(PROC, "--state", self.state, "tail", "--name", "web")
            self.assertEqual(tail.returncode, 0)
            self.assertIn("# name=web", tail.stdout)
        finally:
            stopped = run_script(PROC, "--state", self.state, "stop", "--name", "web")
            self.assertEqual(stopped.returncode, 0, stopped.stdout + stopped.stderr)

    def test_port_conflict_refuses_spawn(self) -> None:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = int(listener.getsockname()[1])
            result = self.start(
                "conflict",
                [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                port,
            )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("port is already occupied", result.stdout)

    def test_readiness_timeout_terminates_group(self) -> None:
        unavailable = free_port()
        started = self.start(
            "sleepy", [sys.executable, "-c", "import time; time.sleep(30)"]
        )
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        timed_out = run_script(
            PROC,
            "--state",
            self.state,
            "wait-ready",
            "--name",
            "sleepy",
            "--tcp",
            f"127.0.0.1:{unavailable}",
            "--timeout",
            "0.3",
        )
        self.assertEqual(timed_out.returncode, 2, timed_out.stdout + timed_out.stderr)
        status = run_script(PROC, "--state", self.state, "status", "--name", "sleepy")
        payload = last_json(status)
        self.assertEqual(payload["status"], "timeout")
        self.assertFalse(payload["alive"])

    def test_orphan_cleanup_is_dry_run_then_explicit(self) -> None:
        command = [
            sys.executable,
            "-c",
            "import subprocess; subprocess.Popen(['sleep', '30'])",
        ]
        started = self.start("orphan", command)
        self.assertIn(started.returncode, {0, 2}, started.stdout + started.stderr)
        dry = run_script(PROC, "--state", self.state, "cleanup-orphans")
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("orphan", last_json(dry)["orphans"])
        cleaned = run_script(
            PROC,
            "--state",
            self.state,
            "cleanup-orphans",
            "--yes",
            "--timeout",
            "0.5",
        )
        self.assertEqual(cleaned.returncode, 0, cleaned.stdout + cleaned.stderr)
        payload = last_json(cleaned)
        self.assertTrue(any(action["name"] == "orphan" for action in payload["actions"]))


class BoundedReadSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="read-eval-")
        self.addCleanup(self.temporary.cleanup)
        self.cache = Path(self.temporary.name) / "cache.json"

    def test_search_outline_cap_and_duplicate_detection(self) -> None:
        search = run_script(
            READ,
            "--cache",
            self.cache,
            "search",
            "R1. Grounding",
            ROOT / "AGENTS.md",
            "--fixed",
            "--context",
            "1",
        )
        self.assertEqual(search.returncode, 0, search.stdout + search.stderr)
        outline = run_script(
            READ, "--cache", self.cache, "outline", ROOT / "AGENTS.md"
        )
        self.assertEqual(outline.returncode, 0, outline.stdout + outline.stderr)
        self.assertIn("Trigger Routing Table", outline.stdout)
        first = run_script(
            READ,
            "--cache",
            self.cache,
            "read",
            ROOT / "README.md",
            "--lines",
            "2",
            "--bytes",
            "80",
        )
        second = run_script(
            READ,
            "--cache",
            self.cache,
            "read",
            ROOT / "README.md",
            "--lines",
            "2",
            "--bytes",
            "80",
        )
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("cursor=", first.stdout)
        self.assertTrue(second.stdout.startswith("DUPLICATE_UNCHANGED"), second.stdout)


class CheckedExecutionSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="exec-eval-")
        self.addCleanup(self.temporary.cleanup)
        self.state = Path(self.temporary.name) / "state.json"

    def test_exit_propagation_anti_loop_timeout_and_preflight(self) -> None:
        passed = run_script(
            EXEC,
            "--state",
            self.state,
            "--timeout",
            "5",
            "--",
            sys.executable,
            "-c",
            "print('ok')",
        )
        self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)

        failing = (
            EXEC,
            "--state",
            self.state,
            "--timeout",
            "5",
            "--",
            sys.executable,
            "-c",
            "raise RuntimeError('stable failure')",
        )
        first = run_script(*failing)
        second = run_script(*failing)
        self.assertEqual(first.returncode, 1, first.stdout + first.stderr)
        self.assertIn("status=FIRST_FAILURE", first.stdout)
        self.assertEqual(second.returncode, 75, second.stdout + second.stderr)
        self.assertIn("status=STOP_AND_DIAGNOSE", second.stdout)

        timed = run_script(
            EXEC,
            "--state",
            self.state,
            "--timeout",
            "0.2",
            "--",
            sys.executable,
            "-c",
            "import time; time.sleep(5)",
        )
        self.assertEqual(timed.returncode, 124, timed.stdout + timed.stderr)
        self.assertIn("timed_out=true", timed.stdout)

        missing = run_script(
            EXEC,
            "--state",
            self.state,
            "--require",
            "definitely-not-installed-agent-guardrails",
            "--",
            sys.executable,
            "-c",
            "print('never')",
        )
        self.assertEqual(missing.returncode, 127, missing.stdout + missing.stderr)


class WebRetrievalSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="web-eval-")
        self.addCleanup(self.temporary.cleanup)
        self.state = Path(self.temporary.name) / "web.json"
        self.source = ROOT / "evals/fixtures/source_snapshot.txt"

    def test_query_budget_excerpt_verify_and_fallback(self) -> None:
        question = "current example project version"
        for attempt in range(1, 5):
            planned = run_script(
                WEB, "next", "--question", question, "--state", self.state
            )
            self.assertEqual(planned.returncode, 0, planned.stdout + planned.stderr)
            self.assertEqual(last_json(planned)["attempt"], attempt)
        exhausted = run_script(
            WEB, "next", "--question", question, "--state", self.state
        )
        self.assertEqual(exhausted.returncode, 2)
        self.assertEqual(last_json(exhausted)["status"], "UNKNOWN")

        excerpt = run_script(
            WEB, "excerpt", "--file", self.source, "--term", "2.4.1"
        )
        self.assertEqual(excerpt.returncode, 0, excerpt.stdout + excerpt.stderr)
        self.assertIn("> ", excerpt.stdout)
        verified = run_script(
            WEB,
            "verify",
            "--url",
            "https://example.com/docs?utm_source=test",
            "--file",
            self.source,
            "--version",
            "2.4.1",
            "--date",
            "2026-12-01",
        )
        self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
        self.assertEqual(
            last_json(verified)["checks"]["canonical_url"], "https://example.com/docs"
        )
        missing = run_script(
            WEB,
            "verify",
            "--url",
            "https://example.com/docs",
            "--file",
            self.source,
            "--version",
            "9.9.9",
        )
        self.assertEqual(missing.returncode, 2)
        fallback = run_script(WEB, "fallback", "--reason", "offline")
        self.assertEqual(fallback.returncode, 2)
        self.assertIsNone(last_json(fallback)["answer"])


class HookAdapterSmoke(unittest.TestCase):
    def test_pre_guard_is_advisory_and_strict_can_reject(self) -> None:
        advisory = run_script(
            PRE_HOOK,
            stdin=json.dumps({"tool_name": "shell", "command": "npm run dev"}),
        )
        self.assertEqual(advisory.returncode, 0)
        self.assertEqual(json.loads(advisory.stdout)["decision"], "warn")
        strict = run_script(
            PRE_HOOK,
            "--strict",
            stdin=json.dumps({"command": "rm tests/test_auth.py"}),
        )
        self.assertEqual(strict.returncode, 2)
        self.assertEqual(json.loads(strict.stdout)["decision"], "warn")

    def test_post_truncator_keeps_error_and_bounds_output(self) -> None:
        huge = "HEAD\n" + ("noise\n" * 1000) + "ERROR root cause\n" + ("tail\n" * 1000)
        result = run_script(
            POST_HOOK,
            "--max-bytes",
            "400",
            stdin=json.dumps({"output": huge}),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["truncated_by_adapter"])
        self.assertLessEqual(len(payload["output"].encode("utf-8")), 400)
        self.assertIn("ERROR root cause", payload["output"])
        self.assertTrue(payload["output"].startswith("HEAD"))


class TriggerSetContract(unittest.TestCase):
    def test_trigger_set_has_balanced_valid_cases(self) -> None:
        path = ROOT / "evals/trigger_cases.jsonl"
        rows = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(rows), 18)
        self.assertEqual(len({row["id"] for row in rows}), 18)
        for row in rows:
            self.assertIn("prompt", row)
            self.assertIsInstance(row["should_trigger"], bool)
            if row["should_trigger"]:
                self.assertTrue(row["expected_skill"])
            else:
                self.assertIsNone(row["expected_skill"])
        self.assertGreaterEqual(sum(not row["should_trigger"] for row in rows), 4)
        self.assertTrue(any(row["id"] == "steer-implicit-reversal" for row in rows))


if __name__ == "__main__":
    unittest.main()
