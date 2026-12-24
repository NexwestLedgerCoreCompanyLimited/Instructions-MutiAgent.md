---
name: web-retrieval
description: Use for web research, current facts, official docs, changing APIs, package versions, release dates, URL verification, citations or offline retrieval. Skip local-only questions and explicit no-browsing requests.
---

# Check a source

Example request — “Verify the version and release date from the publisher.”
Set W to the absolute path of this skill's scripts/web_guard.py. Stay in the project.

1. Get a bounded query. Stop after the first query and three reformulations.

       python3 "$W" next --question "current Python stable version"

2. Search with the host web tool. Prefer official docs, releases and standards.
   Save the fetched text as response.txt in a managed temporary directory.
3. Extract evidence. Replace the example values with the actual claim.

       python3 "$W" excerpt --file response.txt --term "Python"
       python3 "$W" verify --url https://www.python.org/downloads/ --file response.txt --version 3.14.2 --date 2025-12-05

4. Check context manually. Quote only exact excerpts. Cite title, canonical URL,
   access date and publication/update date when available. Label secondary sources.
5. If offline, blocked, empty or exhausted, report UNKNOWN.

       python3 "$W" fallback --reason offline

The script never fetches. URL shape and matching strings alone cannot prove a claim.
