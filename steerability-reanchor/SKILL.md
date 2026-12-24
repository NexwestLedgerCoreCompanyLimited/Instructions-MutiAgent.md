---
name: steerability-reanchor
description: Use immediately when a user correction, contradiction, reversal, scope change, or stale-plan warning appears in an active task, including instead, no, revert, actually, wait, stop that, keep X but remove Y, or changed constraints. Before any edit, emit a four-line Delta Contract. Do not use for an ordinary added detail that does not invalidate an assumption.
---

# Apply a correction

Example request — “Keep the CLI, remove the web UI.” Check `git diff --stat`
for earlier changes in both areas. Preserve unrelated user edits.

Re-anchor to the latest instruction before touching files or tools.

## Delta Contract

Emit exactly these four labeled lines before the next edit:

    Dropped Assumptions: <assumptions invalidated by the correction>
    New Constraint: <latest instruction>
    Preserved Requirements: <older requirements that still apply>
    Files Affected: <planned paths or NONE>

## Procedure

1. Re-read the latest correction and identify the assumption it invalidates.
2. Search for work produced from that assumption.
3. Apply the minimum superseding edit.
4. Verify obsolete code, text, state, or tests were removed or replaced.
5. Report the verification and anything intentionally preserved.

Never cling to a stale plan. Never silently drop an earlier requirement that
the correction did not replace.
