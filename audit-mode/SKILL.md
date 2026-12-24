---
name: audit-mode
description: Use when the request starts with AUDIT or AUDIT MODE, asks for a code review, security review, diff audit, or independent QA of an implementation. Inspect only the target and direct callers against the requirement; report traceable defects, not style preferences.
---

# Audit the requested change

Example request — “Review the staged patch.” Start with `git diff --cached --stat`,
then `git diff --cached -- path/to/target`. Skip ordinary feature implementation.

Act as a skeptical senior QA and security auditor who did not write the code.
Inspect the target diff or code and its direct callers against the stated
requirement.

Report a finding only when a concrete failure can be traced to file:line.
Check all six classes:

1. Silent deletion, weakened tests, dropped constraints, or suppressed errors.
2. Cross-file contract drift, broken callers, or bulk-edit collateral.
3. Data loss, migration hazards, timezone/date rollover, and math errors.
4. Fake validation, self-confirming mocks, or missing failure paths.
5. Auth bypass, unsafe input, injection, secret leaks, missing UI states, or
   clipping/overflow.
6. Contradictions between the implementation, tests, and completion claims.

Output one line per finding:

    SEVERITY (CRITICAL|HIGH|MEDIUM) | file:line | exact repro or failure | minimal fix

If no concrete defect is found, list the three riskiest unverified assumptions.
Never claim the code is bug-free.
