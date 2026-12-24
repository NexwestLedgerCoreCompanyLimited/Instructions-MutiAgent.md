# Guardrails Suite Plan

## Release contract

- Keep all seven skill IDs, four CLI paths, exit codes, state formats and
  advisory filter interfaces below. Limit the installed policy to 39 lines.
- Build a new local marketplace in a fresh directory. Never edit user config.
  Ship Codex and Claude Code manifests and an OpenCode v2 server plugin.
- Route prompts to skill IDs. Deny common bare servers and warn on large reads.
  Track successful edit events per session. Ask once at Stop for a passing
  checked test after edits. Never execute proposed input from a hook.
- Use project-defined argv for any language. Test real CLI exits and hook
  payloads, keep offline routing results separate from model evaluations.
- Verify each batch before the next. Publish only to the approved origin/main.

| Batch | Scope | Check |
| --- | --- | --- |
| 1 | PLAN, PROGRESS, AGENTS | baseline suite and policy length |
| 2 | four workflow skills | validate metadata and CLI paths |
| 3 | three domain skills, prompt router, routing tests | positive and negative cases |
| 4 | read, process, checked runner, regression tests | unittest |
| 5 | pre/post adapters, lifecycle, hook tests | stdin/stdout and failure cases |
| 6 | registration, OpenCode adapter, packaging, integration tests | isolated install |
| 7 | bilingual README, hook reference, comparison tasks, PROGRESS | full checks and publication |

The following records the first release. The release contract above supersedes
its 100-line policy limit and advisory-only distribution.

## Initial release

## Locked Contract

- Runtime: Python 3 standard library only; POSIX process groups are the primary path.
- CLI output: compact JSON or labeled text; exit 0 on success.
- Shared exit codes: 2 conflict/timeout/UNKNOWN, 3 missing target, 4 usage,
  75 STOP_AND_DIAGNOSE, 124 command timeout, 127 missing preflight binary.
- State lives under .agent-guardrails/ in the working tree unless a CLI flag
  points it elsewhere. That directory is ignored by Git.
- Process cleanup is dry-run by default. Killing tracked groups requires --yes.
- Hook adapters are advisory and non-destructive. Harness-specific hook schemas
  that cannot be verified locally are labeled NEEDS VERIFICATION.
- The suite never claims a check passed without raw command output and its exit
  code.

## Impact List

- Policy: AGENTS.md routes symptoms to deterministic scripts and on-demand skills.
- Skills: process-control, bounded-read, exec-build-test, web-retrieval,
  steerability-reanchor, audit-mode, data-security-ui-qa.
- CLIs: proc_guard.py, smart_read.py, run_checked.py, web_guard.py.
- Adapters: generic stdin/stdout pre-tool guard and post-tool truncator.
- Verification: persisted unittest smoke tests plus 18 trigger/behavior cases.
- Distribution: README, MIT license, Git repository, public GitHub repository.

## Phases

1. Foundation: plan, progress ledger, license, ignore rules.
2. Policy surface: slim AGENTS.md, README, steerability and extracted domain skills.
3. Process control: proc_guard.py and its skill contract.
4. Bounded reading: smart_read.py and its skill contract.
5. Checked execution: run_checked.py and its skill contract.
6. Web retrieval: web_guard.py and its skill contract.
7. Optional adapters: advisory pre/post hook examples.
8. Evaluation: smoke tests for every CLI, trigger cases, documented harness limits.
9. Proof and publication: full test run, diff stat, commit, public GitHub push.

## Acceptance

- Every CLI has at least one real smoke test with persisted fixtures or a live
  temporary process.
- Port conflicts, readiness timeout, orphan cleanup, output truncation,
  duplicate-read detection, exit propagation, and anti-loop triggering are
  exercised.
- AGENTS.md is at most 100 lines and contains no specialized R9/R10/R11/R14 body.
- Public repository creation uses the exact requested display name where the
  host accepts it; otherwise the README title stays exact and the GitHub slug is
  documented.
