---
name: exec-build-test
description: Use before builds, tests, lint, typecheck, compilers, package scripts, or any command that can hang or fail repeatedly. Triggers include npm test, pytest, cargo test, make, long logs, timeout risk, and the same failure appearing twice. Do not wrap a fast read-only command with no failure or timeout risk.
---

# Checked Execution

Run one-shot engineering commands through the checked wrapper.

    python3 scripts/run_checked.py --timeout 120 -- \
      python3 -m unittest discover -s evals -v
    python3 scripts/run_checked.py --cwd web --require node -- npm test

The wrapper prints preflight facts, the sanitized command, command exit code,
root-cause digest, bounded raw tail, anti-loop state, and Git diff stat.

## Interpretation

- Preserve the command exit code in the report.
- Wrapper exit 124 means timeout; 127 means a required binary was absent.
- Wrapper exit 75 means STOP_AND_DIAGNOSE: the same command and error hash failed
  twice consecutively. Change the diagnosis or approach before running again.
- Never hide a nonzero exit behind a pipe or a success message.
- State defaults to .agent-guardrails/exec_state.json.
