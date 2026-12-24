#!/usr/bin/env python3
"""Advisory pre-tool guard for long servers, bulk edits, and destructive paths."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from hook_io import disabled, read_input
from pathlib import Path
from typing import Any


SERVER_PATTERNS = [
    re.compile(r"^(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:dev|start|serve|watch)(?:\s|$)"),
    re.compile(r"^(?:vite(?!\s+(?:build|optimize)\b)|webpack serve|next dev|nuxt dev|flask run|uvicorn|rails server)(?:\s|$)"),
    re.compile(r"^python(?:3(?:\.\d+)?)?\s+(?:-m (?:http\.server|uvicorn|flask run)|manage\.py runserver)\b"),
]
BULK_EDIT = re.compile(
    r"(?:\bsed\s+-[^;\n]*i|\bperl\s+-[^;\n]*p[^;\n]*i|\brg\b[^;\n]*--replace)"
)
TEST_PATH = re.compile(r"(?:^|/)(?:tests?|__tests__|spec)(?:/|$)|(?:^|/)[^/]+_test\.\w+$")


def _parse(stdin: str) -> tuple[dict[str, Any], str | None]:
    try:
        value = json.loads(stdin) if stdin.strip() else {}
    except json.JSONDecodeError as exc:
        return {}, f"invalid JSON adapter input: {exc.msg}"
    if not isinstance(value, dict):
        return {}, "adapter input must be a JSON object"
    return value, None


def _tokens(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return command.split()


def large_read(candidate: str, threshold: int, cwd: Path) -> str | None:
    try:
        path = cwd / Path(candidate).expanduser()
        if path.is_file() and path.stat().st_size > threshold:
            return "Large file. Use bounded-read with a line or byte limit."
    except (OSError, ValueError, RuntimeError):
        return None
    return None


def commands(command: str):
    lexer = shlex.shlex(command.replace("\n", ";"), posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        tokens = _tokens(command)
    part = []
    for token in tokens + [";"]:
        if re.fullmatch(r"[;&|()]+", token):
            if part:
                part[0] = Path(part[0]).name
                yield part
                part = []
        elif part or not (re.match(r"^\w+=", token) or token in {"env", "exec", "npx", "bunx"}):
            part.append(token)


def _inspect(command: str, huge_file_bytes: int, cwd: Path = Path(".")) -> list[str]:
    reasons: list[str] = []
    for tokens in commands(command):
        if tokens[1:] in (["--version"], ["--help"], ["-h"]):
            continue
        if any(pattern.match(" ".join(tokens)) for pattern in SERVER_PATTERNS):
            reasons.append("long-running server detected; start it through process-control/scripts/proc_guard.py")
        if tokens[0] == "cat":
            for path in tokens[1:]:
                if not path.startswith("-"):
                    warning = large_read(path, huge_file_bytes, cwd)
                    if warning:
                        reasons.append(warning)
                        break
        if tokens[0] in {"rm", "unlink"}:
            removed = [token for token in tokens[1:] if not token.startswith("-")]
            if any(TEST_PATH.search(token.replace("\\", "/")) for token in removed):
                reasons.append("command appears to remove a persisted test path")
    if BULK_EDIT.search(command):
        reasons.append(
            "bulk in-place edit detected; dry-run, inspect matches, and cap changes at 10 files"
        )
    return reasons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--huge-file-bytes", type=int, default=262144)
    args = parser.parse_args(argv)
    payload, error = _parse(read_input())
    if disabled("PreToolUse"):
        print(json.dumps({"decision": "allow", "reasons": []}))
        return 0
    command = payload.get("command")
    if command is None:
        arguments = payload.get("arguments")
        if isinstance(arguments, dict):
            command = arguments.get("command")
    if error:
        result = {"decision": "warn", "reasons": [error]}
    elif not isinstance(command, str) or not command.strip():
        result = {"decision": "allow", "reasons": []}
    else:
        reasons = _inspect(command, args.huge_file_bytes)
        result = {"decision": "warn" if reasons else "allow", "reasons": reasons}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 2 if args.strict and result["decision"] == "warn" else 0


if __name__ == "__main__":
    sys.exit(main())
