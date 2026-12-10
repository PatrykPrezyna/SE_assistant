# Spec 0065: A stale view does not overwrite a regenerated one

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-045.

## Problem

In the Vaccum Cleaner project the assistant applied the decomposition
again with more chunks. `system_architecture.py` rewrote
`architecture.sysml` and `views/decomposition.json` with every chunk.
34 seconds later the page, which still held the Decomposition view it
had read before, saved it: a pan or a zoom saves the whole view, and
`PUT /api/views/<id>` replaced the file. The old element list came
back, and the diagram showed 4 chunks of 17. Two tabs on one view
overwrite each other the same way.

## Behavior

- `GET /api/views/<id>` adds `revision`, a fingerprint of the file's
  bytes. It is not stored in the file.
- The page keeps the `revision` with the view and sends it with every
  save. After a save it takes the `revision` the answer gives.
- `PUT /api/views/<id>` with a `revision` that is not the file's merges:
  the file's `elements` stay (and its other fields, such as `kind`); the
  save brings `view` (pan and zoom), `options`, `hiddenEdges`, `name`,
  `description`, and the positions of the elements that are still on
  the view. An element that is new in the file keeps the file's
  position. The answer has `merged: true` and the merged `view`; the
  page draws it.
- A `PUT` without `revision` (a script, an older page) is written as
  sent, as before.
- An element the person added or removed on the old copy, after the
  file changed, is not kept: the file decides what is on the view.

## Tests

- `ViewApiTests.test_a_save_from_an_older_copy_keeps_what_the_file_has_since`
- `ViewApiTests.test_created_view_is_seeded_empty`,
  `ViewApiTests.test_put_updates_existing_view`,
  `ViewApiTests.test_put_to_new_id_creates_it` (read `revision`)
