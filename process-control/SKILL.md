---
name: process-control
description: Use before starting, monitoring or stopping a server, watcher, daemon or background job, including readiness, occupied ports and orphan cleanup. Skip one-shot builds and tests.
---

# Manage a process

Example request — “Start the preview, wait for it, then stop it.”
Set P to the absolute path of this skill's scripts/proc_guard.py. Stay in the project.

    python3 "$P" port-owner --port 8080
    python3 "$P" start --name web --port 8080 -- python3 -m http.server 8080 --bind 127.0.0.1
    python3 "$P" status --name web
    python3 "$P" wait-ready --name web --tcp 127.0.0.1:8080 --timeout 10
    python3 "$P" tail --name web --lines 40
    python3 "$P" stop --name web
    python3 "$P" cleanup-orphans

- Use one readiness probe (--http URL, --tcp HOST:PORT or --log-regex PATTERN).
- start refuses live duplicate names and busy ports. Never kill the port owner.
- Use a new session/group with closed stdin. Read logs by bounded tail.
- A readiness timeout stops the tracked group. On POSIX stop uses TERM then KILL.
- Check ownership first. Cleanup reports only. Add --yes only for confirmed tracked orphans and stale metadata.
- Keep state private. Use --state PATH before the action for parallel tasks. Default is .agent-guardrails/processes.json.
- Exit 2 means conflict/timeout, 3 missing state, 4 invalid input.
