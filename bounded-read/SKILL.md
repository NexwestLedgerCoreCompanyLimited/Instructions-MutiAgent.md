---
name: bounded-read
description: Use to find a symbol, outline a source file, inspect a long log, or avoid large or repeated file reads. Skip small files needed in full once.
---

# Read only what you need

Example request — “Where is parseProfile defined?”
Set R to the absolute path of this skill's scripts/smart_read.py. Stay in the project.

    python3 "$R" search parseProfile src --fixed --context 2
    python3 "$R" outline src/profile.ts
    python3 "$R" read src/profile.ts --start 40 --lines 60
    python3 "$R" read src/profile.ts --start 100 --byte-offset 200

- Search first. Use the outline to pick a range. Check skipped_files and truncated.
- Default cap is 200 lines or 8192 bytes. Continue at cursor=line:byte, not a guessed line.
- DUPLICATE_UNCHANGED means reuse the previous slice. Use --force only to restore lost context.
- Set SMART_READ_CACHE per session. Default is .agent-guardrails/read_cache.json.
- Search exit 1 means no match, 3 missing path, 4 invalid input. Never expect a complete log dump.
