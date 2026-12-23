# Optional Hook Adapters

These adapters are harness-neutral filters. They read one JSON object from
stdin, write one JSON object to stdout, and never execute the proposed command.

## Contract

Pre-tool input:

    {"tool_name": "shell", "command": "npm run dev"}

Pre-tool output:

    {"decision": "warn", "reasons": ["route long-running server through proc_guard.py"]}

Post-tool input:

    {"output": "very long command output"}

Post-tool output preserves other object fields and replaces only output with a
bounded head, root error lines, and tail.

## Commands

    python3 hooks/pre_tool_guard.py
    python3 hooks/pre_tool_guard.py --strict
    python3 hooks/post_tool_truncate.py --max-bytes 12000

Without --strict, the pre-tool adapter always exits 0 and only advises. With
--strict, warnings exit 2. Malformed adapter input is reported in JSON and does
not execute anything.

## Harness Registration

Register the command through the hook mechanism documented by the installed
harness. Exact hook event names and configuration schemas for Codex CLI,
OpenCode, VS Code, and Claude Code are NEEDS VERIFICATION; this repository does
not invent them.

If a harness has no lifecycle hooks, route through AGENTS.md and run the
standalone scripts directly. Disable an adapter by removing its hook entry; the
scripts do not install, modify, or delete anything.
