"""Assemble an offline marketplace without touching existing host settings."""

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKET = "mutiagent-local"
NAME = "guardrails"
VERSION = "1.0.0"
SKILLS = ("process-control", "bounded-read", "web-retrieval", "exec-build-test",
          "steerability-reanchor", "data-security-ui-qa", "audit-mode")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def build(target):
    target.mkdir(parents=True, exist_ok=False)
    plugin = target / "plugins" / NAME
    source = f"./plugins/{NAME}"
    info = {"name": NAME, "version": VERSION, "description": "Route coding tasks, manage servers and verify project tests."}
    save(plugin / ".codex-plugin/plugin.json", {**info, "skills": "./skills/"})
    author = {"name": "Instructions MutiAgent.md contributors"}
    save(plugin / ".claude-plugin/plugin.json", {**info, "author": author})
    save(target / ".agents/plugins/marketplace.json", {"name": MARKET, "plugins": [{
        "name": NAME, "source": {"source": "local", "path": source},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "category": "Productivity",
    }]})
    save(target / ".claude-plugin/marketplace.json", {
        "name": MARKET, "owner": author, "description": info["description"],
        "plugins": [{**info, "source": source}],
    })
    handler = {"type": "command", "command": 'python3 -B "${CLAUDE_PLUGIN_ROOT}/hooks/agent_hook.py"', "timeout": 5}
    save(plugin / "hooks/hooks.json", {"hooks": {
        "UserPromptSubmit": [{"hooks": [handler]}],
        "PreToolUse": [{"matcher": "^(Bash|Read)$", "hooks": [handler]}],
        "PostToolUse": [{"matcher": "^(Bash|Write|Edit|MultiEdit|NotebookEdit|apply_patch)$", "hooks": [handler]}],
        "Stop": [{"hooks": [handler]}],
    }})
    for name in SKILLS:
        dest = plugin / "skills" / name
        dest.mkdir(parents=True)
        shutil.copyfile(ROOT / name / "SKILL.md", dest / "SKILL.md")
        for script in (ROOT / name / "scripts").glob("*.py"):
            (dest / "scripts").mkdir(exist_ok=True)
            shutil.copyfile(script, dest / "scripts" / script.name)
    for hook in (ROOT / "hooks").glob("*.py"):
        shutil.copyfile(hook, plugin / "hooks" / hook.name)
    shutil.copyfile(ROOT / "LICENSE", plugin / "LICENSE")
    shutil.copyfile(ROOT / "AGENTS.md", target / "AGENTS.md")
    save(plugin / "package.json", {**info, "type": "module", "main": "./index.js", "private": True})
    shutil.copyfile(ROOT / "hooks/opencode.mjs", plugin / "index.js")
    return plugin


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new marketplace directory")
    args = parser.parse_args()
    try:
        print(build(args.output.expanduser().absolute()))
    except FileExistsError:
        parser.error("destination exists, choose a new directory")
    except OSError as exc:
        parser.error(str(exc))
