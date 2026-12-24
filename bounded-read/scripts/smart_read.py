#!/usr/bin/env python3
"""Search-first, cached, byte-capped file reading for agents."""

from __future__ import annotations

import argparse
import ast
import codecs
import fnmatch
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


EXIT_OK = 0
EXIT_NO_MATCH = 1
EXIT_MISSING = 3
EXIT_USAGE = 4
IGNORED_PARTS = {
    ".git",
    ".agent-guardrails",
    ".venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _error(message: str, code: int) -> int:
    print(f"ERROR {message}", file=sys.stderr)
    return code


def _cache_load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "reads": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "reads": {}}
    if not isinstance(value, dict):
        return {"version": 1, "reads": {}}
    value.setdefault("version", 1)
    value.setdefault("reads", {})
    return value


def _cache_save(path: Path, value: dict[str, Any]) -> None:
    reads = value.get("reads", {})
    entries: list[tuple[str, dict[str, Any]]] = []
    if isinstance(reads, dict):
        for key, rows in reads.items():
            for row in rows:
                entries.append((key, row))
    entries.sort(key=lambda item: item[1].get("at", ""), reverse=True)
    retained: dict[str, list[dict[str, Any]]] = {}
    for key, row in entries[:200]:
        retained.setdefault(key, []).append(row)
    value["reads"] = retained
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _cache_has(
    path: Path, file_path: Path, start: int, byte_offset: int, end: int, digest: str,
    bytes_emitted: int,
) -> bool:
    cache = _cache_load(path)
    rows = cache.get("reads", {}).get(str(file_path.resolve()), [])
    return any(
        row.get("start") == start
        and row.get("byte_offset") == byte_offset
        and row.get("end") == end
        and row.get("bytes_emitted") == bytes_emitted
        and row.get("file_hash") == digest
        for row in rows
    )


def _cache_add(
    path: Path,
    file_path: Path,
    start: int,
    byte_offset: int,
    end: int,
    digest: str,
    bytes_emitted: int,
) -> None:
    cache = _cache_load(path)
    key = str(file_path.resolve())
    cache.setdefault("reads", {}).setdefault(key, []).append(
        {
            "start": start,
            "byte_offset": byte_offset,
            "end": end,
            "file_hash": digest,
            "bytes_emitted": bytes_emitted,
            "at": _now(),
        }
    )
    _cache_save(path, cache)


def _iter_files(
    inputs: Iterable[str], pattern: str, max_files: int
) -> tuple[list[Path], int]:
    files: list[Path] = []
    skipped = 0
    seen: set[Path] = set()
    for raw in inputs:
        base = Path(raw).expanduser()
        candidates = [base] if base.is_file() else base.rglob("*") if base.is_dir() else []
        for candidate in candidates:
            if not candidate.is_file():
                continue
            if any(part in IGNORED_PARTS for part in candidate.parts):
                continue
            if not (
                fnmatch.fnmatch(candidate.name, pattern)
                or fnmatch.fnmatch(str(candidate), pattern)
            ):
                continue
            resolved = candidate.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            if len(files) >= max_files:
                skipped += 1
                continue
            files.append(candidate)
    return sorted(files), skipped


def _cmd_search(args: argparse.Namespace) -> int:
    flags = 0 if args.case_sensitive else re.IGNORECASE
    try:
        pattern = (
            re.compile(re.escape(args.pattern), flags)
            if args.fixed
            else re.compile(args.pattern, flags)
        )
    except re.error as exc:
        return _error(f"invalid pattern: {exc}", EXIT_USAGE)
    if args.max_matches <= 0 or args.context < 0:
        return _error("max-matches must be positive and context non-negative", EXIT_USAGE)

    files, skipped_files = _iter_files(args.paths, args.glob, args.max_files)
    if not files and any(not Path(path).exists() for path in args.paths):
        return _error("one or more search paths do not exist", EXIT_MISSING)

    output: list[str] = []
    output_bytes = 0
    matches = 0
    matched_files = 0
    truncated = False
    for path in files:
        try:
            if path.stat().st_size > args.max_file_bytes:
                skipped_files += 1
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            skipped_files += 1
            continue
        lines = text.splitlines()
        selected: dict[int, bool] = {}
        file_matches = 0
        for index, line in enumerate(lines, start=1):
            if not pattern.search(line):
                continue
            if matches >= args.max_matches:
                truncated = True
                break
            matches += 1
            file_matches += 1
            low = max(1, index - args.context)
            high = min(len(lines), index + args.context)
            for number in range(low, high + 1):
                selected[number] = selected.get(number, False) or number == index
        if file_matches:
            matched_files += 1
        for number in sorted(selected):
            marker = ":" if selected[number] else "-"
            row = f"{path}{marker}{number}{marker} {lines[number - 1]}"
            row_bytes = len(row.encode("utf-8")) + 1
            if output_bytes + row_bytes > args.max_output_bytes:
                truncated = True
                break
            output.append(row)
            output_bytes += row_bytes
        if truncated and matches >= args.max_matches:
            break

    print(
        f"# matches={matches} files={matched_files} skipped_files={skipped_files} "
        f"truncated={str(truncated).lower()} bytes={output_bytes}"
    )
    if output:
        print("\n".join(output))
    return EXIT_OK if matches else EXIT_NO_MATCH


class _PythonOutline(ast.NodeVisitor):
    def __init__(self) -> None:
        self.stack: list[str] = []
        self.items: list[tuple[str, int, str]] = []

    def _visit_named(self, kind: str, node: ast.AST, name: str) -> None:
        qualified = ".".join([*self.stack, name])
        self.items.append((kind, getattr(node, "lineno", 0), qualified))
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_named("class", node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_named("function", node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_named("async-function", node, node.name)

    def visit_Assign(self, node: ast.Assign) -> None:
        if any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets):
            self.items.append(("export-list", node.lineno, "__all__"))
        self.generic_visit(node)


def _python_outline(path: Path, text: str) -> list[tuple[str, int, str]]:
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError:
        return []
    visitor = _PythonOutline()
    visitor.visit(tree)
    return visitor.items


def _markdown_outline(text: str) -> list[tuple[str, int, str]]:
    items = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match:
            items.append((f"h{len(match.group(1))}", number, match.group(2)))
    return items


def _code_outline(text: str) -> list[tuple[str, int, str]]:
    patterns = [
        ("class", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)")),
        ("function", re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)")),
        ("interface", re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)")),
        ("type", re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)")),
        ("enum", re.compile(r"^\s*(?:export\s+)?enum\s+([A-Za-z_$][\w$]*)")),
        ("export", re.compile(r"^\s*export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)")),
        ("symbol", re.compile(r"^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(")),
    ]
    items = []
    for number, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in patterns:
            match = pattern.search(line)
            if match:
                items.append((kind, number, match.group(1)))
                break
    return items


def _cmd_outline(args: argparse.Namespace) -> int:
    path = Path(args.path).expanduser()
    if not path.is_file():
        return _error(f"file does not exist: {path}", EXIT_MISSING)
    if args.max_items <= 0:
        return _error("max-items must be positive", EXIT_USAGE)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return _error(str(exc), EXIT_MISSING)
    if path.suffix.lower() in {".md", ".markdown"}:
        items = _markdown_outline(text)
    elif path.suffix.lower() == ".py":
        items = _python_outline(path, text)
        if not items:
            items = _markdown_outline(text) + _code_outline(text)
    else:
        items = _markdown_outline(text) + _code_outline(text)
    items.sort(key=lambda item: item[1])
    emitted: list[str] = []
    used = 0
    truncated = len(items) > args.max_items
    for kind, number, name in items[: args.max_items]:
        row = f"{kind} {path}:{number}: {name}"
        row_bytes = len(row.encode("utf-8")) + 1
        if used + row_bytes > args.max_bytes:
            truncated = True
            break
        emitted.append(row)
        used += row_bytes
    print(
        f"# outline={path} items={len(emitted)} total={len(items)} "
        f"truncated={str(truncated).lower()} bytes={used}"
    )
    if emitted:
        print("\n".join(emitted))
    return EXIT_OK


def _read_range(path: Path, start: int, offset: int, max_lines: int, max_bytes: int):
    if min(start, offset + 1) < 1:
        raise ValueError("start must be positive and byte offset non-negative")
    # Hash the whole file for cache correctness, retaining only the requested window.
    digest = hashlib.sha256()
    content = bytearray()
    number = 1
    end = start - 1
    cursor = None
    position = 0
    pending_cr = b""
    with path.open("rb") as source:
        while True:
            block = source.read(65536)
            digest.update(block)
            data = pending_cr + block
            pending_cr = b""
            if block and data.endswith(b"\r"):
                data, pending_cr = data[:-1], b"\r"
            if cursor:
                number += data.count(b"\n") + data.count(b"\r") - data.count(b"\r\n")
                if data:
                    position = int(not data.endswith((b"\r", b"\n")))
            else:
                for part in data.splitlines(keepends=True):
                    if number >= start and cursor is None:
                        skip = max(0, offset - position) if number == start else 0
                        room = max_bytes - len(content)
                        if number >= start + max_lines or not room:
                            cursor = (number, position)
                        elif skip <= len(part):
                            content.extend(part[skip:skip + room])
                            end = number
                            if len(part) > skip + room:
                                cursor = (number, position + skip + room)
                    position += len(part)
                    if part.endswith((b"\r", b"\n")):
                        if number == start and offset > position:
                            raise ValueError("byte offset exceeds the start line length")
                        number += 1
                        position = 0
            if not block:
                break
    total = number - 1 + bool(position)
    if start > total + 1 or (start == number and offset > position):
        raise ValueError("line or byte offset outside file")
    if cursor and cursor[1]:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="surrogateescape")
        decoder.decode(content)
        pending = len(decoder.getstate()[0])
        if pending:
            del content[-pending:]
            if not content:
                raise ValueError("increase --bytes to fit a UTF-8 character")
            cursor = (cursor[0], cursor[1] - pending)
    return bytes(content), end, cursor, total, digest.hexdigest()


def _cmd_read(args: argparse.Namespace) -> int:
    path = Path(args.path).expanduser()
    if not path.is_file():
        return _error(f"file does not exist: {path}", EXIT_MISSING)
    if args.lines <= 0 or args.bytes <= 0:
        return _error("lines and bytes must be positive", EXIT_USAGE)
    try:
        content, end, cursor, total, digest = _read_range(
            path, args.start, args.byte_offset, args.lines, args.bytes
        )
    except OSError as exc:
        return _error(str(exc), EXIT_MISSING)
    except ValueError as exc:
        return _error(str(exc), EXIT_USAGE)
    cache_path = Path(args.cache).expanduser().resolve()
    if not args.force and _cache_has(
        cache_path, path, args.start, args.byte_offset, end, digest, len(content)
    ):
        print(
            f"DUPLICATE_UNCHANGED {path}:{args.start}-{end} "
            f"hash={digest[:16]} use --force to read again"
        )
        return EXIT_OK
    cursor_text = (
        f"{cursor[0]}:{cursor[1]}" if cursor is not None else "END"
    )
    header = (
        f"# {path} lines={args.start}-{end}/{total} cursor={cursor_text} "
        f"file_hash={digest[:16]} bytes={len(content)}\n"
    )
    sys.stdout.buffer.write(header.encode("utf-8"))
    sys.stdout.buffer.write(content)
    if content and not content.endswith(b"\n"):
        sys.stdout.buffer.write(b"\n")
    _cache_add(
        cache_path,
        path,
        args.start,
        args.byte_offset,
        end,
        digest,
        len(content),
    )
    return EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache",
        default=os.environ.get(
            "SMART_READ_CACHE", ".agent-guardrails/read_cache.json"
        ),
        help="session cache path (default: %(default)s)",
    )
    sub = parser.add_subparsers(dest="action", required=True)

    search = sub.add_parser("search", help="regex search with a bounded context")
    search.add_argument("pattern")
    search.add_argument("paths", nargs="+")
    search.add_argument("--glob", default="*")
    search.add_argument("--context", type=int, default=2)
    search.add_argument("--max-matches", type=int, default=40)
    search.add_argument("--max-files", type=int, default=2000)
    search.add_argument("--max-file-bytes", type=int, default=2_000_000)
    search.add_argument("--max-output-bytes", type=int, default=65536)
    search.add_argument("--fixed", action="store_true")
    search.add_argument("--case-sensitive", action="store_true")
    search.set_defaults(handler=_cmd_search)

    outline = sub.add_parser("outline", help="extract headings, classes, functions, exports")
    outline.add_argument("path")
    outline.add_argument("--max-items", type=int, default=80)
    outline.add_argument("--max-bytes", type=int, default=8192)
    outline.set_defaults(handler=_cmd_outline)

    read = sub.add_parser("read", help="read a capped line/byte range")
    read.add_argument("path")
    read.add_argument("--start", type=int, default=1)
    read.add_argument("--byte-offset", type=int, default=0)
    read.add_argument("--lines", type=int, default=200)
    read.add_argument("--bytes", type=int, default=8192)
    read.add_argument("--force", action="store_true")
    read.set_defaults(handler=_cmd_read)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
