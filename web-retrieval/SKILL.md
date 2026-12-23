---
name: web-retrieval
description: Use for web search, current facts, changing APIs, package versions, release notes, URL checks, publication dates, or citation snippets. Triggers include latest, current, official docs, verify this link, and when local sources are absent. Do not use for stable general knowledge already answered by local project files or when the user explicitly asks for no browsing.
---

# Web Retrieval

Use a short, multi-angle query budget and quote only fetched source text.

## Workflow

1. Call next to obtain the next bounded query:

       python3 scripts/web_guard.py next --question "current Python stable version"

2. Search or fetch with the harness's available web tool.
3. Save the actual response text locally, extract exact evidence, and verify claims:

       python3 scripts/web_guard.py excerpt --file response.txt --term "Python 3"
       python3 scripts/web_guard.py verify \
         --url https://www.python.org/downloads/ --file response.txt \
         --version 3.14.2 --date 2026-12-01

4. Prefer official documentation, the primary repository or release feed,
   standards, and the publisher's own page. Use secondary sources only when the
   primary source is unavailable, and say so.

5. Stop after three reformulations. If retrieval is offline, blocked, empty, or
   exhausted, report UNKNOWN:

       python3 scripts/web_guard.py fallback --reason offline

## Evidence Rules

- Quote only text returned by excerpt; never paraphrase inside quotation marks.
- Include the canonical URL, source title, access date, and publication or
  update date when available.
- Match the version and date in the claim to the source. A URL being valid does
  not prove its content.
- The script never fetches the network. The harness tool must do that, and the
  response must be saved before excerpt or verify.
