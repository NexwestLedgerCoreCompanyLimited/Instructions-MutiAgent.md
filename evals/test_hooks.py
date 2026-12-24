"""Native wire examples with actual checked-command stdout and isolated state."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from test_guardrail_cli import EXEC, POST_HOOK, PRE_HOOK, ROOT, run_script


HOOK = ROOT / "hooks/agent_hook.py"


class HookTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)
        self.env = dict(os.environ, GUARDRAILS_STATE_DIR=folder.name, GUARDRAILS_DISABLE="", GUARDRAILS_TEST_ARGV="")
        self.base = {"cwd": folder.name, "session_id": "test", "tool_use_id": "call-1"}

    def send(self, event, tool="", args=None, **extra):
        payload = dict(self.base, hook_event_name=event, tool_name=tool, tool_input=args or {})
        payload.update(extra)
        result = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(payload),
                                env=self.env, timeout=5, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_prompt(self):
        self.assertIn("web-retrieval", self.send("UserPromptSubmit", prompt="ตรวจเวอร์ชันล่าสุด")["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.send("UserPromptSubmit", prompt="Thanks!"), {})
        self.env["GUARDRAILS_DISABLE"] = "UserPromptSubmit"
        self.assertEqual(self.send("UserPromptSubmit", prompt="ตรวจเวอร์ชันล่าสุด"), {})

    def test_shell_checks(self):
        for command in ("npm run dev", "cd web && pnpm dev", "python3 -m http.server 8000",
                        "echo proc_guard.py; npx vite", "npm run dev | tee output", "uvicorn app:app"):
            result = self.send("PreToolUse", "Bash", {"command": command})
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny", command)
        for command in ("npm test", "echo 'npm run dev'", "vite build", "vite --version", "uvicorn --help",
                        "python3 proc_guard.py start --name web -- npm run dev"):
            self.assertEqual(self.send("PreToolUse", "Bash", {"command": command}), {}, command)
        self.env["GUARDRAILS_DISABLE"] = "1"
        self.assertEqual(self.send("PreToolUse", "Bash", {"command": "npm run dev"}), {})

    def test_whole_file_warning_and_bounded_reads(self):
        path = self.cwd / "large file.txt"
        path.write_bytes(b"z" * 262145)
        for tool, args in (("Read", {"file_path": path.name}), ("Bash", {"command": "cat 'large file.txt'"})):
            result = self.send("PreToolUse", tool, args)
            self.assertIn("bounded-read", result["hookSpecificOutput"]["additionalContext"])
        for command in ("head -n 10 'large file.txt'", "tail -c 12 'large file.txt'"):
            self.assertEqual(self.send("PreToolUse", "Bash", {"command": command}), {})
        self.assertEqual(self.send("PreToolUse", "Read", {"file_path": path.name, "limit": 20}), {})

    def test_stop_once_and_session_isolation(self):
        self.assertEqual(self.send("Stop"), {})
        self.send("PostToolUse", "apply_patch", {"command": "*** Begin Patch"})
        self.assertEqual(self.send("Stop", session_id="another"), {})
        self.assertEqual(self.send("Stop")["decision"], "block")
        self.assertEqual(self.send("Stop"), {})
        self.send("PostToolUse", "Write")
        self.assertEqual(self.send("Stop", stop_hook_active=True), {})
        self.assertEqual(self.send("Stop"), {})
        self.env["GUARDRAILS_DISABLE"] = "PostToolUse"
        self.send("PostToolUse", "Edit")
        self.assertEqual(self.send("Stop"), {})

    def test_concurrent_stops_across_calendar_boundaries(self):
        for invalid in (None, "", 0, -1):
            self.assertEqual(self.send("PostToolUse", "Write", session_id=invalid), {})
        self.env["TZ"] = "Pacific/Kiritimati"
        self.send("PostToolUse", "Write")
        self.send("PostToolUse", "Write")
        self.env["TZ"] = "Pacific/Honolulu"
        with ThreadPoolExecutor(max_workers=3) as pool:
            replies = list(pool.map(self.send, ["Stop"] * 3))
        self.assertEqual(sum(reply.get("decision") == "block" for reply in replies), 1)
        self.assertEqual(self.send("Stop"), {})

    def test_latest_edit_and_real_proof(self):
        argv = [sys.executable, "-B", "-m", "unittest", "discover", "-s", "evals", "-p", "test_routes.py"]
        options = ["--state", str(self.cwd / "run.json"), "--verify", "--"]
        args = {"command": shlex.join([sys.executable, str(EXEC), *options, *argv])}
        self.env["GUARDRAILS_TEST_ARGV"] = json.dumps(argv)
        self.send("PostToolUse", "Edit")
        self.send("PreToolUse", "Bash", args)
        result = run_script(EXEC, *options, *argv)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.send("PostToolUse", "Bash", args, tool_response={"stdout": result.stdout})
        self.assertEqual(self.send("Stop"), {})
        self.send("PreToolUse", "Bash", args)
        self.send("PostToolUse", "Edit")
        self.send("PostToolUse", "Bash", args, tool_response=result.stdout)
        self.assertEqual(self.send("Stop")["decision"], "block")
        self.send("PostToolUse", "Write")
        self.env["GUARDRAILS_TEST_ARGV"] = '["npm","test"]'
        self.send("PreToolUse", "Bash", args)
        self.send("PostToolUse", "Bash", args, tool_response=result.stdout)
        self.assertEqual(self.send("Stop")["decision"], "block")
        self.env["GUARDRAILS_TEST_ARGV"] = ""
        bad = [*argv, "-s", "not-a-test-directory"]
        args["command"] = shlex.join([sys.executable, str(EXEC), *options, *bad])
        self.send("PreToolUse", "Bash", args)
        failure = run_script(EXEC, *options, *bad)
        self.assertNotEqual(failure.returncode, 0)
        self.send("PostToolUse", "Bash", args, tool_response=failure.stdout)
        self.assertEqual(self.send("Stop")["decision"], "block")

    def test_adapter_limits(self):
        self.assertEqual(run_script(HOOK, stdin="[").returncode, 1)
        self.assertEqual(run_script(PRE_HOOK, "--strict", stdin="[]").returncode, 2)
        self.assertEqual(run_script(POST_HOOK, "--max-bytes", 0, stdin="{}").returncode, 4)
        plain = run_script(POST_HOOK, stdin='{"output":"ok"}')
        self.assertFalse(json.loads(plain.stdout)["truncated_by_adapter"])
        self.env["GUARDRAILS_DISABLE"] = "1"
        for hook in (PRE_HOOK, POST_HOOK):
            raw = '{"command":"npm run dev","output":"ok"}'
            p = subprocess.run([sys.executable, "-B", hook], input=raw, text=True,
                               capture_output=True, env=self.env, timeout=5, check=True)
            if hook == PRE_HOOK:
                self.assertEqual(json.loads(p.stdout)["decision"], "allow")
            else:
                self.assertEqual(p.stdout, raw)

    def test_unclosed_stdin_has_a_deadline(self):
        with subprocess.Popen([sys.executable, "-B", HOOK], stdin=subprocess.PIPE) as process:
            self.assertEqual(process.wait(timeout=5), 124)
