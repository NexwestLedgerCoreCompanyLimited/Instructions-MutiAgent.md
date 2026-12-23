#!/usr/bin/env python3
"""Advisory pre-tool guard for long servers, bulk edits, and destructive paths."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any


SERVER_PATTERNS = [
    re.compile(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?dev(?:\s|$)"),
    re.compile(r"\b(?:vite|webpack\s+serve|next\s+dev|nuxt\s+dev|flask\s+run)(?:\s|$)"),
    re.compile(r"\buvicorn\s+\S+"),
    re.compile(r"\bpython(?:3)?\s+-m\s+http\.server\b"),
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


def _huge_cat(command: str, threshold: int) -> str | None:
    tokens = _tokens(command)
    for index, token in enumerate(tokens[:-1]):
        if token not in {"cat", "head", "tail"}:
            continue
        for candidate in tokens[index + 1 :]:
            if candidate.startswith("-"):
                continue
            path = Path(candidate).expanduser()
            try:
                if path.is_file() and path.stat().st_size > threshold:
                    return f"{path} is {path.stat().st_size} bytes; use bounded-read"
            except OSError:
                continue
    return None


def _inspect(command: str, huge_file_bytes: int) -> list[str]:
    reasons: list[str] = []
    if any(pattern.search(command) for pattern in SERVER_PATTERNS) and "proc_guard.py" not in command:
        reasons.append(
            "long-running server detected; start it through process-control/scripts/proc_guard.py"
        )
    if BULK_EDIT.search(command):
        reasons.append(
            "bulk in-place edit detected; dry-run, inspect matches, and cap changes at 10 files"
        )
    tokens = _tokens(command)
    if tokens and tokens[0] in {"rm", "unlink"}:
        removed = [token for token in tokens[1:] if not token.startswith("-")]
        if any(TEST_PATH.search(token.replace("\\", "/")) for token in removed):
            reasons.append("command appears to remove a persisted test path")
    huge = _huge_cat(command, huge_file_bytes)
    if huge:
        reasons.append(huge)
    return reasons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--huge-file-bytes", type=int, default=262144)
    args = parser.parse_args(argv)
    payload, error = _parse(sys.stdin.read())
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
