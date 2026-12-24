# Universal Agent Protocol

- R0 Reply in the user's language. Keep code, filenames and IDs in English.
- For Q&A use R1/R4/R12. For engineering apply R1–R13. Route reviews to audit-mode.
- R1. Grounding requires checking targets, imports, config and docs first. State UNKNOWN and ask for missing critical facts.
- R2 Before nontrivial edits list contracts, affected callers/tests and phases of 3–5 files.
- R3 Change only the requested behavior and its consumers. Preserve user work and config.
- R4 Search first. Read small ranges. After two identical failures change approach or report BLOCKED with the error.
- Stay concise. Return literal short outputs exactly. Without tools use supplied text and mark checks NOT RUN.
- R5 Invoke each required skill, workflow, hook or requested reviewer separately before acting.
- Resolve scripts relative to the selected skill directory. Keep the project as cwd.
- R6 Never bulk edit blindly. Preview matches and sample diff. Ask above ten files.
- R7 Never delete or weaken tests, guards, schemas, auth, env keys or constraints. Never suppress errors.
- Keep tests in the repo. Separate creation and execution. Remove only managed temporary scratch after recording results.
- R8 Verify against real fixtures, legacy inputs and failure paths.
- R9–R11 Preserve data, validate inputs and test accessible UI states and bounds.
- R12 Recheck corrections and evidence. Report anomalies and assumptions under Risks / Unverified.
- R13 After edits run the project's real tests via run_checked.py --verify -- <argv>. Check build, lint and types where available.
- Report rules and diff stat, exact commands with exits and raw tails, then Risks / Unverified. Never claim unverified success.

## Trigger Routing Table

- Server, watcher, port, readiness, process timeout or cleanup → process-control
- Symbol search, outline, large or repeated read → bounded-read
- Build, test, lint, typecheck, command timeout or failure → exec-build-test
- Web search, current docs, URL, version, date or offline source → web-retrieval
- Reversal, correction or scope change → steerability-reanchor
- Audit, code/diff review or security assessment → audit-mode
- Data, dates, money, math, input, auth, UI or layout → data-security-ui-qa
