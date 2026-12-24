"""Build a fresh distribution and exercise its bundled entry points."""

import json
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_guardrail_cli import ROOT, run_script


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.market = Path(tmp.name) / "local marketplace"
        built = run_script(ROOT / "build_plugin.py", self.market)
        self.assertEqual(built.returncode, 0, built.stderr)
        self.plugin = self.market / "plugins/guardrails"

    def test_package_contract(self):
        policy = (self.market / "AGENTS.md").read_text(encoding="utf-8")
        self.assertLess(len(policy.splitlines()), 40)
        skills = list((self.plugin / "skills").glob("*/SKILL.md"))
        self.assertEqual(len(skills), 7)
        for skill in skills:
            text = skill.read_text(encoding="utf-8")
            self.assertIn(skill.parent.name, policy)
            self.assertIn(f"name: {skill.parent.name}\n", text)
            self.assertIn("\ndescription: Use ", text)
            self.assertLessEqual(len(text.splitlines()), 40)
        scripts = list((self.plugin / "skills").glob("*/scripts/*.py"))
        self.assertEqual(len(scripts), 4)
        for script in scripts:
            result = run_script(script, "--help")
            self.assertEqual(result.returncode, 0, result.stderr)
        existing = self.market / "AGENTS.md"
        existing.write_text("keep my instructions", encoding="utf-8")
        self.assertNotEqual(run_script(ROOT / "build_plugin.py", self.market).returncode, 0)
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep my instructions")

    def test_registered_commands(self):
        hooks = json.loads((self.plugin / "hooks/hooks.json").read_text())["hooks"]
        self.assertEqual(set(hooks), {"PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop"})
        for name, registrations in hooks.items():
            handler = registrations[0]["hooks"][0]
            self.assertTrue(0 < handler["timeout"] <= 5)
            argv = shlex.split(handler["command"].replace("$" + "{CLAUDE_PLUGIN_ROOT}", str(self.plugin)))
            payload = {"hook_event_name": name, "session_id": "one", "tool_name": "Bash",
                       "tool_input": {"command": "npm run dev"}, "prompt": "Run the tests"}
            result = subprocess.run(argv, input=json.dumps(payload), timeout=handler["timeout"],
                                    env=dict(os.environ, GUARDRAILS_STATE_DIR=str(self.market), GUARDRAILS_DISABLE=""),
                                    text=True, capture_output=True, check=True)
            reply = json.loads(result.stdout)
            if name == "PreToolUse":
                self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")
            elif name == "UserPromptSubmit":
                self.assertIn("exec-build-test", reply["hookSpecificOutput"]["additionalContext"])
            else:
                self.assertEqual(reply, {})
