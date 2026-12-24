"""Codex and Claude Code lifecycle events. Never run a proposed tool call."""

import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from hook_io import disabled, read_input
from pre_tool_guard import _inspect, _parse, commands, large_read
from route import route

EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch"}
SHELL = {"Bash", "shell"}
LIMIT = 256 * 1024


def context(event, message):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": message}}


def verification(command):
    if "run_checked.py" not in command:
        return False
    parts = list(commands(command))
    if len(parts) != 1:
        return False
    tokens = parts[0]
    if re.fullmatch(r"python(?:3(?:\.\d+)?)?", tokens[0]):
        tokens = tokens[1:]
        if tokens[:1] == ["-B"]:
            tokens = tokens[1:]
    if not tokens or Path(tokens[0]).name != "run_checked.py" or "--" not in tokens:
        return False
    split = tokens.index("--")
    if "--verify" not in tokens[:split] or not tokens[split + 1:]:
        return False
    expected = os.environ.get("GUARDRAILS_TEST_ARGV")
    return not expected or tokens[split + 1:] == json.loads(expected)


def gate(payload, event, edit):
    session = payload.get("session_id")
    if not isinstance(session, str) or not session:
        return {}
    root = Path(os.getenv("GUARDRAILS_STATE_DIR") or os.getenv("PLUGIN_DATA")
                or os.getenv("CLAUDE_PLUGIN_DATA") or Path.home() / ".agent-guardrails")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = hashlib.sha256(session.encode()).hexdigest()
    call = payload.get("tool_use_id")
    if event != "Stop" and not edit and (not isinstance(call, str) or not call):
        return {}
    with closing(sqlite3.connect(root / "verification.sqlite", timeout=0.5)) as db, db:
        db.execute("PRAGMA journal_mode=PERSIST")
        db.execute("CREATE TABLE IF NOT EXISTS checks (session TEXT PRIMARY KEY, state TEXT)")
        if edit or event == "PreToolUse":
            state = "dirty" if edit else "running:" + str(call)
            db.execute("INSERT OR REPLACE INTO checks VALUES (?, ?)", (key, state))
        elif event == "PostToolUse":
            response = payload.get("tool_response")
            if isinstance(response, dict):
                response = response.get("stdout", response.get("output"))
            if isinstance(response, str):
                response = response.replace("\r\n", "\n").partition("RAW_TAIL")[0]
            if isinstance(response, str) and "RESULT\ncommand_exit_code=0\nverification=PASS\nwrapper_exit_code=0\n" in response:
                db.execute("UPDATE checks SET state='passed' WHERE session=? AND state=?",
                           (key, "running:" + str(call)))
        elif event == "Stop":
            changed = db.execute("UPDATE checks SET state='reported' WHERE session=? AND state NOT IN ('passed','reported')", (key,))
            if changed.rowcount and not payload.get("stop_hook_active"):
                return {"decision": "block", "reason": (
                    "No passing test receipt. Load exec-build-test and run the project tests via python3 "
                    "\"/absolute/path/to/run_checked.py\" --verify -- <test argv>. "
                    "If blocked or failing, report the failure and do not claim success."
                )}
    return {}


def handle(payload):
    event = payload.get("hook_event_name")
    if not isinstance(event, str) or disabled(event):
        return {}
    if event == "UserPromptSubmit":
        prompt = payload.get("prompt")
        skill = route(prompt) if isinstance(prompt, str) else None
        return context(event, f"Load the {skill} skill before acting.") if skill else {}
    if event == "Stop":
        return gate(payload, event, False)
    if event not in {"PreToolUse", "PostToolUse"}:
        return {}
    tool = payload.get("tool_name")
    args = payload.get("tool_input")
    if not isinstance(tool, str) or not isinstance(args, dict):
        return {}
    cwd = Path(payload.get("cwd") or ".")
    if event == "PostToolUse" and tool in EDITS:
        return gate(payload, event, True)
    if tool == "Read" and event == "PreToolUse" and not args.get("limit"):
        path = args.get("file_path")
        warning = large_read(path, LIMIT, cwd) if isinstance(path, str) else None
        return context(event, warning) if warning else {}
    command = args.get("command")
    if tool not in SHELL or not isinstance(command, str):
        return {}
    if event == "PreToolUse":
        reasons = _inspect(command, LIMIT, cwd)
        if any(reason.startswith("long-running") for reason in reasons):
            return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny",
                                           "permissionDecisionReason": " ".join(reasons[:3])}}
        if reasons:
            return context(event, " ".join(reasons[:3]))
    if verification(command):
        return gate(payload, event, False)
    return {}


if __name__ == "__main__":
    payload, error = _parse(read_input())
    if error:
        sys.exit(error)
    try:
        print(json.dumps(handle(payload)))
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        sys.exit(f"guardrails hook failed: {exc}")
