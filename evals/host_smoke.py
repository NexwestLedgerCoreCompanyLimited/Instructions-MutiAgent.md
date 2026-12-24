"""Opt-in local host checks. Use disposable homes and no model requests."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(home):
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "CODEX_HOME": str(home / ".codex"),
           "CLAUDE_CONFIG_DIR": str(home / ".claude"), "XDG_CONFIG_HOME": str(home / ".config"),
           "XDG_CACHE_HOME": str(home / ".cache"), "XDG_DATA_HOME": str(home / ".local/share"),
           "XDG_STATE_HOME": str(home / ".local/state"), "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
    project = home / "project"
    project.mkdir()
    (home / ".codex").mkdir()
    market = home / "market with spaces"
    plugin = market / "plugins/guardrails"

    def run(*args):
        print("+", *args, flush=True)
        proc = subprocess.run(args, cwd=project, env=env, text=True, capture_output=True, timeout=30)
        if args[0] == "opencode":
            print(*(line for line in proc.stderr.splitlines() if 'loading plugin' in line or 'level=ERROR' in line), sep="\n")
        else:
            print(proc.stdout[-900:], proc.stderr[-600:], flush=True)
        proc.check_returncode()
        return proc.stderr

    run(sys.executable, "-B", ROOT / "build_plugin.py", market)
    run("codex", "plugin", "marketplace", "add", market)
    run("codex", "plugin", "add", "guardrails@mutiagent-local")
    assert list((home / ".codex").rglob("agent_hook.py"))
    run("codex", "plugin", "remove", "guardrails@mutiagent-local")
    run("codex", "plugin", "marketplace", "remove", "mutiagent-local")
    run("claude", "plugin", "validate", "--strict", market)
    run("claude", "plugin", "validate", "--strict", plugin)
    run("claude", "plugin", "marketplace", "add", market, "--scope", "local")
    run("claude", "plugin", "install", "guardrails@mutiagent-local", "--scope", "local")
    assert list((home / ".claude").rglob("agent_hook.py"))
    run("claude", "plugin", "uninstall", "guardrails@mutiagent-local", "--scope", "local", "--keep-data")
    run("claude", "plugin", "marketplace", "remove", "mutiagent-local", "--scope", "local")
    shutil.copytree(plugin, project / ".opencode/plugins/guardrails")
    shutil.copytree(plugin / "skills", project / ".opencode/skills")
    logs = run("opencode", "debug", "agents", "--standalone", "--print-logs", "--log-level", "info")
    assert any("loading plugin" in line and "/guardrails/index.js" in line for line in logs.splitlines())
    assert not any("level=ERROR" in line and "guardrails" in line for line in logs.splitlines())
    run("node", ROOT / "evals/opencode.mjs", plugin)
    print("HOST_SMOKE_OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="guardrails-host-") as folder:
        main(Path(folder))
