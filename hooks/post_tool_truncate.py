#!/usr/bin/env python3
"""Bound tool output while retaining head, error lines, and tail."""

from __future__ import annotations

import argparse
import json
import re
import sys
from hook_io import disabled, read_input
from typing import Any


ERROR = re.compile(
    r"(?i)(\berror\b|\bfailed\b|\bfailure\b|exception|traceback|\bpanic\b|"
    r"\bfatal\b|undefined reference|segmentation fault|assertion(?:error)?)"
)


def _take_bytes(text: str, limit: int, from_end: bool = False) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    chosen = encoded[-limit:] if from_end else encoded[:limit]
    return chosen.decode("utf-8", errors="ignore")


def _truncate(text: str, max_bytes: int) -> str:
    if len(text.encode("utf-8")) <= max_bytes:
        return text
    marker = "\n...<truncated>...\n"
    marker_bytes = len(marker.encode("utf-8"))
    budget = max(32, max_bytes - marker_bytes * 2)
    head_budget = budget // 3
    tail_budget = budget // 2
    error_budget = budget - head_budget - tail_budget
    head = _take_bytes(text, head_budget)
    tail = _take_bytes(text, tail_budget, from_end=True)
    middle_start = len(head)
    middle_end = max(middle_start, len(text) - len(tail))
    middle = text[middle_start:middle_end]
    error_lines: list[str] = []
    seen: set[str] = set()
    for line in middle.splitlines():
        clean = line.strip()
        if clean and ERROR.search(clean) and clean not in seen:
            error_lines.append(clean)
            seen.add(clean)
            if len("\n".join(error_lines).encode("utf-8")) >= error_budget:
                break
    errors = _take_bytes("\n".join(error_lines), error_budget)
    result = f"{head}{marker}{errors}{marker}{tail}"
    return _take_bytes(result, max_bytes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-bytes", type=int, default=12000)
    args = parser.parse_args(argv)
    if args.max_bytes <= 0:
        print(json.dumps({"error": "max-bytes must be positive"}))
        return 4
    raw = read_input()
    if disabled("truncate"):
        print(raw, end="")
        return 0
    try:
        payload: Any = json.loads(raw)
    except json.JSONDecodeError:
        print(_truncate(raw, args.max_bytes), end="")
        return 0
    if isinstance(payload, dict) and isinstance(payload.get("output"), str):
        original = payload["output"]
        payload["output"] = _truncate(original, args.max_bytes)
        payload.setdefault(
            "truncated_by_adapter",
            len(original.encode("utf-8")) > args.max_bytes,
        )
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    print(_truncate(raw, args.max_bytes), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
