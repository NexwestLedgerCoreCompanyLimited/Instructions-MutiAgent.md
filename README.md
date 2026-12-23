# Instructions MutiAgent.md

A dependency-free guardrail suite for coding agents and agent harnesses. It
turns fragile prose rules into small CLIs for process control, bounded reads,
checked execution, and bounded web retrieval. Policy stays short; detailed
rules load only when their trigger appears.

License: MIT.

## Design Tree

    AGENTS.md                         slim always-on policy
    process-control/SKILL.md          server, port, timeout, cleanup routing
      scripts/proc_guard.py
    bounded-read/SKILL.md             search-first, outline, capped ranges
      scripts/smart_read.py
    exec-build-test/SKILL.md          preflight, timeout, digest, anti-loop
      scripts/run_checked.py
    web-retrieval/SKILL.md            query budget and source discipline
      scripts/web_guard.py
    steerability-reanchor/SKILL.md    correction Delta Contract
    audit-mode/SKILL.md               independent QA/security stance
    data-security-ui-qa/SKILL.md      data, input, auth, UI/spatial checks
    hooks/                            advisory stdin/stdout adapters
    evals/                            persisted smoke tests and trigger cases

## Install

Python 3.9 or newer is required. No package installation is needed.

1. Put AGENTS.md at the project root, or merge it into the harness's existing
   instruction file.
2. Copy the skill directories into the skill root supported by the installed
   harness version.
3. Keep each skill's scripts/ directory beside its SKILL.md so relative routes
   remain valid.
4. Run scripts directly from the repository when a harness has no skill loader.

Harness notes:

| Harness | Reliable path | Version-dependent path |
| --- | --- | --- |
| Codex CLI | AGENTS.md at project root; direct CLI use | Skill discovery path: NEEDS VERIFICATION for each release |
| OpenCode | AGENTS.md at project root; direct CLI use | Native skill discovery: NEEDS VERIFICATION |
| VS Code | Open AGENTS.md as workspace policy; run CLIs in its terminal | Agent/skill extension integration: NEEDS VERIFICATION |
| Claude Code | Merge AGENTS.md into project instructions | CLAUDE.md import syntax and .claude/skills discovery: NEEDS VERIFICATION |

Do not assume a hook schema. hooks/ defines a stable stdin/stdout adapter
contract; connect it only through a hook interface documented by the installed
harness.

## CLI Examples

    python3 process-control/scripts/proc_guard.py start \
      --name web --port 8080 -- python3 -m http.server 8080
    python3 process-control/scripts/proc_guard.py wait-ready \
      --name web --tcp 127.0.0.1:8080 --timeout 10
    python3 process-control/scripts/proc_guard.py stop --name web

    python3 bounded-read/scripts/smart_read.py search "class User" src
    python3 bounded-read/scripts/smart_read.py outline src/app.py
    python3 bounded-read/scripts/smart_read.py read src/app.py --start 40

    python3 exec-build-test/scripts/run_checked.py \
      --timeout 120 -- python3 -m unittest discover -s evals -v

    python3 web-retrieval/scripts/web_guard.py next \
      --question "current Python stable version"

Run the persisted suite:

    python3 -m unittest discover -s evals -p "test_*.py" -v

## Safety

- Process cleanup only kills process groups tracked in the state directory.
- cleanup-orphans is a dry run unless --yes is supplied.
- Hook adapters advise; they do not execute or delete anything.
- State is written under .agent-guardrails/ and excluded from Git.

## License

MIT. See LICENSE.
