# Hook reference

[Install](../README.md#install) · [ภาษาไทย](../README.th.md) · [Tests](../evals/test_hooks.py)

The [builder](../build_plugin.py) writes a shared `hooks/hooks.json` for [Codex](https://learn.chatgpt.com/docs/hooks) and [Claude Code](https://code.claude.com/docs/en/hooks). Both expose [CLAUDE_PLUGIN_ROOT](https://developers.openai.com/plugins/build/plugins) to plugin commands. The entry point is [agent_hook.py](agent_hook.py). Enabling a duplicate global hook can duplicate feedback.

## Events

| Event | Input | Result |
| --- | --- | --- |
| UserPromptSubmit | `prompt` | Thai/English [routing rules](route.py) suggest one skill using additionalContext. No match returns `{}`. |
| PreToolUse | Bash `tool_input.command` or Read `file_path` | Deny recognized server commands. Warn on a whole-file read over 256 KiB, bulk in-place edits or removing test paths. |
| PostToolUse | Completed edit or checked Bash result | Invalidate a receipt for Write, Edit, MultiEdit, NotebookEdit or apply_patch. Accept a matching successful test result. |
| Stop | `session_id`, `stop_hook_active` | Request one continuation when tests are missing or have failed. Never retry automatically. |

A command invocation reads one JSON object from stdin. For example, from the checkout:

```sh
printf '%s\n' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"npm run dev"}}' | python3 -B hooks/agent_hook.py
printf '%s\n' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"npm test"}}' | python3 -B hooks/agent_hook.py
```

The first reply contains `permissionDecision: deny`. The second is `{}` so the host retains its normal permission checks. These examples do not launch either command.

## Completion

1. Read the project's documented test command. Run one command from the project root using the literal path to the installed runner. Use `--cwd` for a subproject. Avoid shell chains, aliases for the runner, and pipes.
2. Example for this repository, run from the checkout:

   ```sh
   python3 exec-build-test/scripts/run_checked.py --verify -- python3 -m unittest discover -s evals -v
   ```

3. PreToolUse records the pending invocation. PostToolUse requires a matching session and tool call, both exits zero and a PASS receipt before the raw output tail. A subsequent observed edit invalidates it. A missing or failed run triggers one Stop block. If the host already continued, return the failure and the remaining risk.
4. To require specific test arguments, set an exact JSON array in the host's launch environment. For a project using `npm test`:

   ```sh
   export GUARDRAILS_TEST_ARGV='["npm","test"]'
   ```

   Without this variable the agent selects the test command using `--verify`. An exit code cannot prove test relevance. The comparison covers argv only, not the executable's contents, cwd or environment. Treat this as assistance and retain independent CI checks.

Only session hashes and status or tool-call identifiers go into `verification.sqlite`. Storage preference is `GUARDRAILS_STATE_DIR`, `PLUGIN_DATA`, `CLAUDE_PLUGIN_DATA`, then `~/.agent-guardrails`. Use a private location. Test receipts never depend on local dates. The command runner stores its separate failure streak in the working tree.

## Controls

Set variables **before starting the host**. Restart it after a change. Remove the variable to restore defaults.

| Setting | Effect |
| --- | --- |
| `GUARDRAILS_DISABLE=1` | Disable all bundled hooks. The truncator passes input through. |
| `GUARDRAILS_DISABLE=UserPromptSubmit` | Disable automatic routing hints. |
| `GUARDRAILS_DISABLE=PreToolUse,PostToolUse,Stop` | Disable shell checks and verification tracking together. |
| `GUARDRAILS_DISABLE=Stop` | Disable the completion reminder alone. |
| `GUARDRAILS_DISABLE=truncate` | Disable only the optional output filter. |

Each event name can be disabled individually. Disabling just one half of receipt tracking can cause missing evidence. The Python entry points stop themselves after 3 seconds, even on unclosed stdin. Input is capped at 2 MiB. Native hook commands have a 5-second timeout. A malformed event, timeout or host policy can prevent enforcement. No hook deletes files, sends signals to existing jobs, starts the proposed command or issues a model request.

### OpenCode v2

The [adapter](opencode.mjs) uses [permission evaluation](https://opencode.ai/docs/build/plugins/server) on shell resources. It preserves an existing denial, asks on warnings or helper failure, and denies a detected server. Its Python helper has a 4-second host timeout. Disable with `PreToolUse` or `1`. OpenCode has no Stop adapter in this package. Use [the runner](../exec-build-test/SKILL.md) for test evidence.

### Optional standalone filters

The original filters accept JSON on stdin and are available for custom integrations.

```sh
printf '%s\n' '{"tool_name":"shell","command":"npm run dev"}' | python3 hooks/pre_tool_guard.py
printf '%s\n' '{"command":"npm run dev"}' | python3 hooks/pre_tool_guard.py --strict
printf '%s\n' '{"output":"example"}' | python3 hooks/post_tool_truncate.py --max-bytes 12000
```

The first returns `{"decision":"warn","reasons":[...]}` with exit 0. Strict mode exits 2 on a warning. The post filter preserves other fields, caps the output, retains error lines when possible and sets `truncated_by_adapter`. It also accepts raw text. It is intentionally separate from the native PostToolUse handler.

## Limits

- Shell matching is heuristic. Aliases, dynamic commands, other shells and indirect writes may escape detection. Read checks cover the host's Read event, when available, and simple `cat` commands. A warning does not authorize a tool.
- Prompt matching is a hint. It cannot measure model selection or guarantee obedience.
- A host that truncates stdout before the result marker, omits events or changes tool IDs may miss a passing receipt. The single continuation prevents a loop.
- Hooks and manual process management have different responsibilities. Only [proc_guard.py](../process-control/SKILL.md) manages tracked processes. Verify ownership before using `stop` or `cleanup-orphans --yes`.
