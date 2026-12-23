---
name: process-control
description: Use before starting any dev server, watcher, daemon, or background job, and whenever checking readiness, handling a port conflict, timeout, graceful shutdown, zombie, orphan, or unbounded blocking command. Route bare npm run dev, pnpm dev, vite, next dev, and similar long-running commands through proc_guard.py. Do not use for a one-shot command that exits normally.
---

# Process Control

Never leave an unbounded long-running command attached to the agent turn.

## Commands

    python3 scripts/proc_guard.py start --name web --cwd . --port 8080 \
      -- python3 -m http.server 8080
    python3 scripts/proc_guard.py status
    python3 scripts/proc_guard.py wait-ready --name web \
      --tcp 127.0.0.1:8080 --timeout 10
    python3 scripts/proc_guard.py tail --name web --lines 40
    python3 scripts/proc_guard.py stop --name web
    python3 scripts/proc_guard.py cleanup-orphans
    python3 scripts/proc_guard.py port-owner --port 8080

Choose one readiness signal: --http URL, --tcp HOST:PORT, or
--log-regex PATTERN. A timeout terminates the tracked process group.

## Safety Contract

- State defaults to .agent-guardrails/processes.json. Use --state to isolate
  parallel tasks.
- start refuses a live duplicate name or an occupied port.
- Processes start in a new session/group with stdin closed; output goes to a
  bounded-read log.
- stop sends TERM, waits, then KILL to the tracked group.
- cleanup-orphans reports only. It kills tracked orphan groups and removes
  stale metadata only with --yes. It never scans or kills unrelated processes.
- Exit 2 means conflict/timeout, 3 means missing state, and 4 means bad input.
