---
name: exec-build-test
description: Use to run builds, tests, lint, type checks, compilers, package scripts or one-shot commands that can hang or fail repeatedly. Skip read-only lookups, summaries of existing output and long-running services.
---

# Run and verify

Example request — “Run the project's tests and diagnose any failure.”
Replace /path/to/skill with this skill's absolute directory. Keep the literal script path.
Stay in the project. Run the check as a single command without a pipeline.

1. Read the project's scripts, CI or contributor guide. Use its argv and working directory.
2. Run the relevant check. Use --verify only for the actual test suite after the latest edit.
3. Read the exit code, digest and bounded raw tail. Diagnose failures before retrying.

Examples for projects with these commands:

    python3 "/path/to/skill/scripts/run_checked.py" --timeout 120 --verify -- python3 -m unittest discover -s evals -v
    python3 "/path/to/skill/scripts/run_checked.py" --cwd web --require node --verify -- npm test
    python3 "/path/to/skill/scripts/run_checked.py" -- cargo build

- Never substitute a build, echo or no-op for tests. Report unavailable checks as NOT RUN.
- Report command_exit_code, wrapper exit, raw tail and Git diff stat. Never hide failure behind a pipe.
- Exit 124 means timeout, 127 missing binary. Exit 75 means the same command/error failed twice. Stop and diagnose.
- State defaults to .agent-guardrails/exec_state.json.
