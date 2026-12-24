# Progress

## Completed & Verified

- Verified origin/main at 1af43c8 before release work. The original 10 tests
  passed. Preserved the fixture and original test files.
- 2026-12-24 on macOS arm64 — 26 tests passed under Python 3.9.6 and 3.14.7.
  All seven skill descriptors passed quick_validate.py. The policy has 29 lines.
- The routing helper matched 18 existing cases and 15 additional prompts.
  A separate skill-selection exercise covered 12 prompts without the answer key.
- Exercised temporary servers, timeouts, anti-loop checks, UTF-8 cursors,
  widening a cached read, command receipts, concurrent Stop events, disabled
  hooks, and the original web snapshot. Both README copy examples preserved a
  pre-existing skill and skipped duplicates on the second run.
- Isolated CLI checks installed and removed the plugin with Codex
  0.180.0-alpha.5.1 and Claude Code 2.1.289. Claude strict validation passed.
  OpenCode 2.6.7 logged its loader opening the plugin. Node 26.13.1 exercised
  the permission callback against the packaged Python hook.
- One local observation with a 16 MiB synthetic log of 1,048,576 lines returned
  480 content bytes for 30 lines in 72.5 ms. The duplicate took 69.4 ms.
  PreToolUse on a dev-server command took a median 25.7 ms across 20 fresh
  Python invocations. These timings are machine-specific.

## Remaining Queue

- Run the [paired comparison](evals/COMPARISON.md) in the chosen model and host
  when measuring model behavior. Keep scores blank until observed.

## Key Decisions

- Preserve the title Instructions MutiAgent.md, the MIT license, the four
  Python CLIs and all seven existing skill IDs.
- Build a fresh marketplace and keep the user's existing configuration.
  Use project-defined test argv and a single bounded Stop reminder.
- Keep shell permission checks separate from host-independent CLI tools.

## Open Gotchas/Blockers

- A standalone OpenCode plugin list returned no entries for the project.
  The loader log and handler tests cover different paths from a live turn.
- An exit code does not prove that the agent chose relevant tests. Pin test
  argv where feasible. Shell-only edits or truncated host responses can escape
  tracking. The read cache still scans for the full file hash.
- Live DeepSeek turns, model A/B results, interactive hook trust prompts,
  Cline and VS Code sessions, Windows and Linux were not exercised.
  The web helper checks saved text and cannot prove it came from the URL.
