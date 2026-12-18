# Spec 0130: Remove verified dead code

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-CLI-007.

## Problem

A simplification review named helpers, constants, an import, and one CSS
fragment that nothing in the repository calls. Leaving them in makes the
next reader treat them as part of the behavior.

## Decision

Each name was searched across the repository and found only at its
definition. Those definitions are deleted. Nothing a person can do, and
no route, flag, environment variable, or file format, changes.

- `packagePathsOf` in `viewer.html`, and the four-line comment above it.
- `state_path` in `assistant/activities.py`. The `Path` import existed
  only for that function, so it goes too.
- `DECLARED` and `REPORT_NAMES` in `overview.py`. `REPORTED` stays.
- `VIEW_ID` in `traceability.py`. `KIND` stays.
- `LINE` in the color assignment in `report_pptx.py`. `OK`, `WARN`, and
  `TRACK` stay.
- The unused `os` import in `assistant/server.py`.
- The selector fragment `.edge.flow.hot path.wire`. No script adds the
  class `hot`. `.edge.flow:hover path.wire` stays.
- `activity_edit.SystemUnknown` stays. `app.py` and `assistant/tools.py`
  import it from there.

## Not in scope

- Any change to what the page draws, what a route answers, or how a
  project folder is read.
- Moving registers from yaml into `.sysml` (spec 0113). That work is
  already done and is not part of this cleanup.

## Tests

No new test. The existing suite is the check that behavior is unchanged.
REQ-CLI-007 names `none` because nothing asserts the absence of these
names.
