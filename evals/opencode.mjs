import assert from "node:assert/strict"
import { pathToFileURL } from "node:url"
import { join } from "node:path"

const { default: plugin } = await import(pathToFileURL(join(process.argv[2], "index.js")))
let evaluate
await plugin.setup({
  location: { directory: process.cwd() },
  permission: { hook(name, handler) {
    assert.equal(name, "evaluate")
    evaluate = handler
  } },
})

function check(resources, effect = "allow") {
  const event = { action: "shell", resources, effect }
  evaluate(event)
  return event.effect
}
assert.equal(check(["npm test"]), "allow")
assert.equal(check(["npm test"], "deny"), "deny")
assert.equal(check(["npm test"], "ask"), "ask")
assert.equal(check(["cd web", "npm run dev"]), "deny")
assert.equal(check(["rm tests/example.py"]), "ask")
assert.equal(check(["python3 proc_guard.py start --name web -- npm run dev"]), "allow")
process.env.GUARDRAILS_DISABLE = "PreToolUse"
assert.equal(check(["npm run dev"]), "allow")
console.log("OPENCODE_PERMISSION_OK")
