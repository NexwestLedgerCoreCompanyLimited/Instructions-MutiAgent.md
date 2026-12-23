---
name: bounded-read
description: Use before reading a large file, dumping a directory, searching for a symbol, extracting a structural outline, or re-reading an unchanged line range. Triggers include cat on a large file, repeated Read calls, unknown symbol location, long logs, and context-window pressure. Do not use for a small file that must be read once in full.
---

# Bounded Read

Search first, outline second, and read only the required range.

## Commands

    python3 scripts/smart_read.py search "class User" src --context 2
    python3 scripts/smart_read.py outline src/app.py
    python3 scripts/smart_read.py read src/app.py --start 40 --lines 120
    python3 scripts/smart_read.py read src/app.py --start 161 --byte-offset 200

read defaults to 200 lines and 8 KB, whichever limit arrives first. Its header
contains the file hash and a continuation cursor. Re-reading the same unchanged
slice from the session cache returns DUPLICATE_UNCHANGED; use --force only when
the surrounding context is truly needed again.

## Rules

- Prefer search over a full read when the symbol location is unknown.
- Prefer outline before choosing a range in a large source file.
- Use the returned cursor instead of guessing the next line.
- The cache defaults to .agent-guardrails/read_cache.json.
- Exit 1 from search means no match; exit 3 means a missing path; exit 4 means
  invalid input.
- Never pipe an unbounded log or generated file through this tool expecting a
  complete dump. It intentionally truncates.
