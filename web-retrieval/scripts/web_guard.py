#!/usr/bin/env python3
"""Bound web queries and verify claims against saved source text."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


EXIT_OK = 0
EXIT_UNKNOWN = 2
EXIT_MISSING = 3
EXIT_USAGE = 4
MAX_ATTEMPTS = 4
TRACKING_PARAMS = {"gclid", "fbclid", "mc_cid", "mc_eid"}
SOURCE_POLICY = [
    "official documentation",
    "primary repository or release notes",
    "standard or specification",
    "credible secondary source only when primary is unavailable",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))


def _error(message: str, code: int) -> int:
    _emit({"status": "UNKNOWN", "answer": None, "reason": message})
    return code


def _normal_question(value: str) -> str:
    return " ".join(value.casefold().split())


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "questions": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "questions": {}}
    if not isinstance(value, dict):
        return {"version": 1, "questions": {}}
    value.setdefault("version", 1)
    value.setdefault("questions", {})
    return value


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _query_strategy(question: str, attempt: int) -> tuple[str, str]:
    compact = " ".join(question.split())
    strategies = [
        (compact, "exact"),
        (f"{compact} official documentation", "official-source"),
        (f"{compact} release notes version", "version-and-release"),
        (f'"{compact}" primary source date', "date-and-primary-source"),
    ]
    return strategies[attempt - 1]


def _cmd_next(args: argparse.Namespace) -> int:
    path = Path(args.state).expanduser().resolve()
    state = _load_state(path)
    key = _normal_question(args.question)
    record = state["questions"].setdefault(
        key, {"attempts": 0, "queries": [], "updated_at": _now()}
    )
    if record.get("attempts", 0) >= MAX_ATTEMPTS:
        _emit(
            {
                "status": "UNKNOWN",
                "answer": None,
                "reason": "query budget exhausted",
                "reformulations_used": MAX_ATTEMPTS - 1,
                "source_policy": SOURCE_POLICY,
            }
        )
        return EXIT_UNKNOWN
    attempt = int(record.get("attempts", 0)) + 1
    query, strategy = (
        (args.query, "user-reformulation")
        if args.query
        else _query_strategy(args.question, attempt)
    )
    record["attempts"] = attempt
    record["queries"].append({"query": query, "strategy": strategy, "at": _now()})
    record["updated_at"] = _now()
    _write_state(path, state)
    _emit(
        {
            "status": "SEARCH",
            "attempt": attempt,
            "reformulation": max(0, attempt - 1),
            "reformulations_remaining": max(0, MAX_ATTEMPTS - attempt),
            "query": query,
            "strategy": strategy,
            "source_policy": SOURCE_POLICY,
        }
    )
    return EXIT_OK


def _cmd_reset(args: argparse.Namespace) -> int:
    path = Path(args.state).expanduser().resolve()
    state = _load_state(path)
    key = _normal_question(args.question)
    removed = state["questions"].pop(key, None) is not None
    _write_state(path, state)
    _emit({"status": "RESET", "question": args.question, "removed": removed})
    return EXIT_OK


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


def _source_text(path: Path, max_input_bytes: int) -> tuple[str, bool]:
    data = path.read_bytes()
    truncated = len(data) > max_input_bytes
    data = data[:max_input_bytes]
    text = data.decode("utf-8", errors="replace")
    if path.suffix.lower() in {".html", ".htm"} or text.lstrip().startswith("<"):
        parser = _VisibleText()
        parser.feed(text)
        text = "\n".join(parser.parts)
    return text, truncated


def _canonical_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL must be an absolute http or https URL")
    if parsed.username or parsed.password:
        raise ValueError("URL must not contain credentials")
    query = [
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.casefold().startswith("utm_") and key.casefold() not in TRACKING_PARAMS
    ]
    return urlunsplit(
        (parsed.scheme.casefold(), parsed.netloc.casefold(), parsed.path, urlencode(query), "")
    )


def _cmd_verify(args: argparse.Namespace) -> int:
    try:
        canonical = _canonical_url(args.url)
    except ValueError as exc:
        return _error(str(exc), EXIT_USAGE)
    checks: dict[str, Any] = {
        "url_syntax": "pass",
        "canonical_url": canonical,
        "url_content_binding": "NOT_VERIFIED",
    }
    if args.claimed_date:
        try:
            date.fromisoformat(args.claimed_date)
        except ValueError:
            return _error("claimed date must be YYYY-MM-DD", EXIT_USAGE)
    if not args.file:
        if args.claimed_date or args.version:
            return _error(
                "a saved source file is required to verify date or version claims",
                EXIT_UNKNOWN,
            )
        _emit({"status": "STRUCTURAL_ONLY", "checks": checks})
        return EXIT_OK

    path = Path(args.file).expanduser()
    if not path.is_file():
        return _error(f"source file does not exist: {path}", EXIT_MISSING)
    text, truncated = _source_text(path, args.max_input_bytes)
    folded = text.casefold()
    expected = {
        "date": args.claimed_date,
        "version": args.version,
    }
    missing = [
        label for label, literal in expected.items() if literal and literal.casefold() not in folded
    ]
    checks.update(
        {
            "source_file": str(path.resolve()),
            "source_truncated": truncated,
            "expected": {key: value for key, value in expected.items() if value},
            "missing": missing,
        }
    )
    if missing:
        checks["url_content_binding"] = "NOT_VERIFIED"
        _emit({"status": "UNKNOWN", "answer": None, "checks": checks})
        return EXIT_UNKNOWN
    _emit({"status": "SOURCE_CONTENT_CHECK_PASS", "checks": checks})
    return EXIT_OK


def _cmd_excerpt(args: argparse.Namespace) -> int:
    path = Path(args.file).expanduser()
    if not path.is_file():
        return _error(f"source file does not exist: {path}", EXIT_MISSING)
    if args.max_snippets <= 0 or args.context < 0:
        return _error("max-snippets must be positive and context non-negative", EXIT_USAGE)
    text, truncated = _source_text(path, args.max_input_bytes)
    lines = text.splitlines()
    term = args.term.casefold()
    selected: dict[int, bool] = {}
    snippets = 0
    for number, line in enumerate(lines, start=1):
        if term not in line.casefold():
            continue
        snippets += 1
        for candidate in range(max(1, number - args.context), min(len(lines), number + args.context) + 1):
            selected[candidate] = selected.get(candidate, False) or candidate == number
        if snippets >= args.max_snippets:
            break
    header = (
        f"# source={path} matches={snippets} truncated_input={str(truncated).lower()} "
        f"max_bytes={args.max_bytes}"
    )
    print(header)
    used = len(header.encode("utf-8")) + 1
    if not snippets:
        print("UNKNOWN no exact source snippet matched the term")
        return EXIT_UNKNOWN
    for number in sorted(selected):
        prefix = "> " if selected[number] else "  "
        row = f"{prefix}{path}:{number}: {lines[number - 1]}"
        size = len(row.encode("utf-8")) + 1
        if used + size > args.max_bytes:
            print("... output capped; narrow the term or context")
            break
        print(row)
        used += size
    return EXIT_OK


def _cmd_fallback(args: argparse.Namespace) -> int:
    _emit(
        {
            "status": "UNKNOWN",
            "answer": None,
            "reason": args.reason,
            "detail": args.detail,
            "do_not_guess": True,
            "next_step": "Provide a source, retry later, or narrow the question.",
        }
    )
    return EXIT_UNKNOWN


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)

    next_query = sub.add_parser("next", help="return the next bounded query")
    next_query.add_argument("--question", required=True)
    next_query.add_argument("--query", help="use an explicit reformulation")
    next_query.add_argument(
        "--state",
        default=os.environ.get(
            "WEB_GUARD_STATE", ".agent-guardrails/web_queries.json"
        ),
    )
    next_query.set_defaults(handler=_cmd_next)

    reset = sub.add_parser("reset", help="reset one question budget")
    reset.add_argument("--question", required=True)
    reset.add_argument(
        "--state",
        default=os.environ.get(
            "WEB_GUARD_STATE", ".agent-guardrails/web_queries.json"
        ),
    )
    reset.set_defaults(handler=_cmd_reset)

    verify = sub.add_parser("verify", help="verify URL shape and saved-source claims")
    verify.add_argument("--url", required=True)
    verify.add_argument("--file")
    verify.add_argument("--date", dest="claimed_date")
    verify.add_argument("--version")
    verify.add_argument("--max-input-bytes", type=int, default=2_000_000)
    verify.set_defaults(handler=_cmd_verify)

    excerpt = sub.add_parser("excerpt", help="extract exact source-only snippets")
    excerpt.add_argument("--file", required=True)
    excerpt.add_argument("--term", required=True)
    excerpt.add_argument("--context", type=int, default=1)
    excerpt.add_argument("--max-snippets", type=int, default=3)
    excerpt.add_argument("--max-bytes", type=int, default=4096)
    excerpt.add_argument("--max-input-bytes", type=int, default=2_000_000)
    excerpt.set_defaults(handler=_cmd_excerpt)

    fallback = sub.add_parser("fallback", help="report a clean UNKNOWN state")
    fallback.add_argument(
        "--reason",
        choices=["offline", "blocked", "no-results", "budget-exhausted"],
        required=True,
    )
    fallback.add_argument("--detail")
    fallback.set_defaults(handler=_cmd_fallback)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
