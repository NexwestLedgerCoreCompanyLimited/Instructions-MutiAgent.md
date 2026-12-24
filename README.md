<div align="center">

# Instructions MutiAgent.md

**Small, practical guardrails for coding agents**

<kbd>Python 3.9+</kbd> · <kbd>Standard library</kbd> · <kbd>7 skills</kbd> · <kbd>4 CLI tools</kbd> · <kbd>MIT</kbd>

[คู่มือภาษาไทย](README.th.md) · [Install](#install) · [What goes in AGENTS.md](#after-installation) · [Hook reference](hooks/README.md) · [10 comparison tasks](evals/COMPARISON.md)

</div>

Give a coding agent short instructions, a workflow for each task and a few checks that run outside the model. Designed for small models such as DeepSeek-V4.1-Flash. The tools accept your project's own commands in any programming language. No model subscription or API key is bundled.

> **Try it first** — From this checkout, run `python3 -m unittest discover -s evals -v`. The suite starts temporary local processes. It never calls a model.

## How to choose a layer

| Use this | When the rule needs… | Example from this repository |
| --- | --- | --- |
| [Instructions](AGENTS.md) | The same decision on every task | Respect scope, select a skill, report evidence. Keep this file under 40 lines. |
| **Skill** | Judgment about a particular workflow | Decide whether an occupied port belongs to the current task. Include a trigger, an exclusion and a worked example. |
| **Tool** | A repeatable operation with measurable output | Check a port, cap a read or return a test exit code. Here a tool is a Python CLI. |
| **Hook** | A check at a host event | Deny a common bare dev server before execution. Give the check a deadline and an off switch. |
| **Plugin** | Distribution and registration in a host | Bundle the skills, scripts and host adapters. Keep installation separate from user instructions. |

The workflows target process handling, web evidence, repeated reads, builds, command failures and corrections. No benchmark uplift is assumed. Measure a change with the [paired tasks](evals/COMPARISON.md).

## Install

Use Python 3.9+ on PATH as `python3`. Examples use a POSIX shell. Start in this checkout. Keep the generated marketplace in a stable location. The builder **refuses existing destinations** and never edits host settings.

```sh
MARKET="$HOME/guardrails-market"
python3 build_plugin.py "$MARKET"
KIT="$MARKET/plugins/guardrails"
```

Choose **one** route below from the target project's root in the same shell. Review any trust prompt and restart the session. Check for existing skills and hook registrations before enabling another copy.

| Host | What is available | What was checked |
| --- | --- | --- |
| [Codex](https://developers.openai.com/plugins/build/plugins) | Marketplace, seven skills, four native events | Isolated CLI install and removal |
| [Claude Code](https://code.claude.com/docs/en/plugin-marketplaces) | Local marketplace, seven skills, four native events | Strict validation, local install and removal |
| [OpenCode v2](https://opencode.ai/docs/build/plugins/server) | Project skills and shell permission guard | CLI loader log and handler tests |
| [Cline](https://docs.cline.bot/customization/skills) · [VS Code Copilot](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | Project skills and manual CLI checks | Documented paths only |

### Codex

```sh
codex plugin marketplace add "$MARKET"
codex plugin add guardrails@mutiagent-local
```

These commands register the marketplace in the active Codex home. Review [hook trust](https://learn.chatgpt.com/docs/hooks) before use. For a project-only alternative install the skills below and run checks manually.

### Claude Code

```sh
claude plugin validate --strict "$MARKET"
claude plugin marketplace add "$MARKET" --scope local
claude plugin install guardrails@mutiagent-local --scope local
```

### OpenCode v2

```sh
mkdir -p .opencode/plugins
mkdir .opencode/plugins/guardrails && cp -R "$KIT/." .opencode/plugins/guardrails/
```

Then install the skills below with `DEST=.opencode/skills`. A shell permission check can deny a server command or ask before a large `cat`. Use the checked runner manually for completion. OpenCode v2 uses its own [permissions API](https://opencode.ai/docs/permissions/).

### Skills only

Choose the matching project directory. Run the loop once. It preserves existing skill folders. Record which folders were added for removal.

| Host | Set DEST |
| --- | --- |
| [OpenCode](https://opencode.ai/docs/skills/) | `DEST=.opencode/skills` |
| [Cline](https://docs.cline.bot/customization/skills) | `DEST=.cline/skills` |
| [VS Code Copilot](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | `DEST=.github/skills` |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `DEST=.agents/skills` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `DEST=.claude/skills` |

```sh
mkdir -p "${DEST:?set DEST first}" &&
for src in "$KIT"/skills/*; do
  dest="$DEST/${src##*/}"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    printf 'Kept existing %s\n' "$dest"
    continue
  fi
  mkdir "$dest" && cp -R "$src/." "$dest/" || break
  printf 'Added %s\n' "$dest"
done
```

## After installation

Use **`AGENTS.md`** at the project root, including the final **S**. For a new project use the [full 29-line file](AGENTS.md). For an existing file merge just the missing instructions below. Replace the last line with the project's actual test command. Keep local conventions, safety rules and build steps.

```md
## Agent guardrails
- Reply in the user's language. Verify corrections against the latest request.
- Load process-control for servers, ports and watchers. Stop only owned jobs.
- Load bounded-read for symbol searches, repeated reads or long files.
- Load web-retrieval for current facts and sources. Respect no-browsing requests.
- Load exec-build-test before builds, tests, lint and type checks.
- Load steerability-reanchor on corrections. Keep unchanged requirements.
- Load audit-mode for audits and data-security-ui-qa for data, input, auth or UI changes.
- Use absolute script paths from the selected skill. Keep the project as cwd.
- After edits run the real tests with run_checked.py --verify -- <test argv>.
- Report exit codes, raw output tails, changed files and unverified paths.
- Project tests: python3 -m unittest discover -s evals -v
```

[Claude Code](https://code.claude.com/docs/en/memory) can prefer an existing `CLAUDE.md`. In that case merge a single `@AGENTS.md` line into the root `CLAUDE.md` if it is not already imported. [Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [OpenCode](https://opencode.ai/docs/rules/) and [Cline](https://docs.cline.bot/customization/cline-rules) document their own discovery rules.

> **Check the installation** — Ask “Find where parseProfile is defined” and look for `bounded-read`. Then ask “Explain TCP versus UDP” and expect no routing hint. A skill hint cannot guarantee the model follows it.

## Workflow map

| Request | Skill | Tool or output |
| --- | --- | --- |
| Start a server, check readiness, stop it | [process-control](process-control/SKILL.md) | [proc_guard.py](process-control/scripts/proc_guard.py) |
| Locate a symbol or read a log slice | [bounded-read](bounded-read/SKILL.md) | [smart_read.py](bounded-read/scripts/smart_read.py) |
| Verify a release or cite a source | [web-retrieval](web-retrieval/SKILL.md) | [web_guard.py](web-retrieval/scripts/web_guard.py) checks saved evidence. The host fetches it. |
| Test, build, lint or diagnose a failure | [exec-build-test](exec-build-test/SKILL.md) | [run_checked.py](exec-build-test/scripts/run_checked.py) |
| Apply a correction | [steerability-reanchor](steerability-reanchor/SKILL.md) | Changed and preserved requirements |
| Review a patch | [audit-mode](audit-mode/SKILL.md) | Reproducible findings with file and line |
| Handle data, inputs, auth or layout | [data-security-ui-qa](data-security-ui-qa/SKILL.md) | Boundary checks |

### Use the project's language

Pass argv after `--`. Use the command already defined by the project or CI. Install its toolchain separately. These examples assume the corresponding project and test setup exist.

```sh
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --timeout 120 --verify -- npm test
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- cargo test
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- go test ./...
python3 "$KIT/skills/exec-build-test/scripts/run_checked.py" --verify -- dotnet test
```

For other stacks substitute `./gradlew test`, `bundle exec rake test`, `swift test`, `ctest --test-dir build` or your own executable and arguments. Avoid pipelines. [Pin the exact test argv](hooks/README.md#completion) when a project needs a more specific check.

## Disable or uninstall

Launch a fresh host with `GUARDRAILS_DISABLE=1` to disable hooks. Skills and instructions remain available. See [per-event switches](hooks/README.md#controls).

| Host | Removal |
| --- | --- |
| Codex | `codex plugin remove guardrails@mutiagent-local` then `codex plugin marketplace remove mutiagent-local` |
| Claude Code | `claude plugin uninstall guardrails@mutiagent-local --scope local --keep-data` then `claude plugin marketplace remove mutiagent-local --scope local` |
| OpenCode v2 | Move only the installed `.opencode/plugins/guardrails` directory outside the discovery path. Also remove the added skills as below. |
| Skills only | Move only the directories printed as **Added** outside the skill root. Preserve pre-existing folders. |

Remove only the instruction lines you added. Restart the host. Keep the marketplace until all users of that path are disconnected. Review local state before archiving it. Never commit logs, private state or secrets.

## Verification and limits

```sh
python3 -m unittest discover -s evals -v
# Optional integration checks with all three CLIs and Node installed
python3 evals/host_smoke.py
```

- The offline suite exercises prompt routing, real local processes, command exits, byte cursors, packaging and hook payloads. See [test evidence and gaps](PROGRESS.md).
- Codex and Claude Code ask once at Stop after observed edits without a passing receipt. Shell-only file mutations can be missed. Hooks never execute the proposed command. Keep CI as the final authority.
- Use private, trusted process state. Logs and CLI state default to `.agent-guardrails/`. Add this path to the target project's ignore rules. Orphan cleanup is a dry run unless explicitly confirmed with `--yes`.
- Validation used macOS. Live DeepSeek behavior, benchmark impact, Windows process handling and editor-specific sessions remain unverified.

[MIT License](LICENSE) · [ไทย](README.th.md) · [Hook contracts](hooks/README.md) · [Evaluation worksheet](evals/COMPARISON.md)
