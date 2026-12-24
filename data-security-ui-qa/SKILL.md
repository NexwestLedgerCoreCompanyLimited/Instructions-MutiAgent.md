---
name: data-security-ui-qa
description: Use when a change touches persisted data, migrations, imports, exports, dates, timezones, money, calculations, external input, authentication, authorization, secrets, UI states, accessibility, canvas, 2D/3D positioning, drag-and-drop, rotation, clipping, or overlap. Do not use for purely textual Q&A.
---

# Check affected boundaries

Example request — “Fix missing exports around midnight.” Locate the existing
export test and run it in UTC and the affected timezone, for example
`TZ=UTC python3 -m unittest tests.test_export` in a project with that module.

Load only the sections the change touches, but verify every touched boundary.

## Data, Dates, and Math

- Preserve existing data through migrations, imports, filters, and exports with
  backward-compatible parsing and safe defaults.
- Exercise null/empty, zero, negative, duplicates, concurrency, rounding, and
  date/timezone rollover. Verify records remain visible and exported.
- Use integer/decimal money, never raw binary floating point.

## Security Boundary

- Validate size, type, MIME, extension, range, and path traversal on every
  external payload, query, header, CLI argument, and upload.
- Enforce authentication and authorization on every new or changed endpoint.
- Parameterize queries. Avoid eval, unsafe deserialization, shell
  interpolation, hardcoded secrets, and secret logging.

## UI and Spatial Integrity

- Reuse existing design tokens and components. Preserve responsive breakpoints,
  labels, keyboard focus, and contrast.
- Implement loading, empty, error, and disabled states, not only success.
- For canvas, 2D/3D, drag-and-drop, rotation, or absolute positioning, enforce
  bounds and collision rules so content cannot clip or overlap unintentionally.
