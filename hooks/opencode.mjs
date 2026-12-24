import { execFileSync } from "node:child_process"
import { fileURLToPath } from "node:url"

const guard = fileURLToPath(new URL("./hooks/agent_hook.py", import.meta.url))

export default {
  id: "guardrails",
  async setup(ctx) {
    await ctx.permission.hook("evaluate", event => {
      if (event.action !== "shell" || event.effect === "deny") return
      const disabled = (process.env.GUARDRAILS_DISABLE || "").split(",")
      if (disabled.includes("1") || disabled.includes("PreToolUse")) return
      const input = JSON.stringify({
        hook_event_name: "PreToolUse",
        cwd: ctx.location.directory,
        tool_name: "Bash",
        tool_input: { command: event.resources.join("\n") },
      })
      try {
        const output = execFileSync("python3", ["-B", guard], {
          input, encoding: "utf8", timeout: 4000, maxBuffer: 65536, stdio: "pipe",
        })
        const result = JSON.parse(output).hookSpecificOutput
        if (result?.permissionDecision === "deny") {
          event.effect = "deny"
          event.message = result.permissionDecisionReason
        } else if (result?.additionalContext) {
          event.effect = "ask"
          event.message = result.additionalContext
        }
      } catch {
        event.effect = "ask"
        event.message = "Guardrails unavailable. Check Python 3 and the installed plugin path."
      }
    })
  },
}
