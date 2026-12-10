# Spec 0079: One activity view per use case

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-VIEW-050 (and REQ-ACTV-016).

## Problem

The Vacuum Cleaner project had two views of the activity CleanClassroom:
`activity-cleanclassroom.json` and `activity-cleanclassroom-2.json`. Two
writers make activity views:

- Define operational scenarios (`operational_scenarios.py`, spec 0029)
  writes one for each use case that has none, after it looks at the
  files in `views/`.
- The viewer (`ensureActivityView`) asks the server for one when the
  user opens an activity, after it looks at the list of views the page
  loaded.

The assistant wrote `activity-cleanclassroom.json` while the page held
an older list. When the user opened the activity, the viewer found no
view for it and posted a new one. `POST /api/views` saw the id taken and
wrote `activity-cleanclassroom-2.json`. Positions saved in one of the two
were not in the other.

## Behavior

- `POST /api/views` with `kind: activity` and an `activityOwner` that a
  view in `views/` already shows writes nothing. It answers with that
  view's listing entry, so the viewer opens it.
- The viewer adds the answer to its list only when the list does not
  have that id yet.
- A view of another kind, or of another use case, is created as before.

The duplicate in the Vacuum Cleaner project was removed. The view kept
is `activity-cleanclassroom.json`, the one saved last.

## Tests

- `ViewApiTests.test_creating_an_activity_view_that_exists_returns_the_one_on_disk`
