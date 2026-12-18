# Spec 0133: Shared view-edit skeleton

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-CLI-009.

Simplification review item T2-2. No new behavior.

## Problem

`stakeholder_edit.py` and `context_edit.py` each had their own copy of
the same edit machinery:

- `apply_edit` turned a body that is not a JSON object, or a raised
  activity error, into the shared refusal dict.
- `_text` kept a string as one line of at most 500 characters.
- `_load` read the list and refused a marker file the tool could not
  read, so an edit would not add a second list beside it.
- `_write` took a snapshot, ran the view's activities, put the folder
  back on any error, refused a new parser warning, left `views/` out of
  the result, and returned `{ok, message, changed, files, addedIds, showIds}`.

A later change to one copy could drop the rollback or the `views/`
filter.

## Decision

Those four live in `activity_files.py`, which both modules already
import as `af`.

| Helper | What stays with the view |
|---|---|
| `apply_edit(folder, body, edit, refuse)` | The view's `_apply`, and `model_edit._err` as `refuse`. |
| `clipped_text(value)` | Nothing. Both views call it. |
| `load_for_edit(script, folder, marker, error, message)` | The script, the marker file, the error class, and the sentence. |
| `commit_edit(...)` | `activity_ids`, the error class, `message`, `ids_of`, and `refuse`. |

`commit_edit` runs activities in the handbook's order, and only those
whose id is in `activity_ids`. It snapshots the folder, reads the
warnings, then runs. Any exception puts every file back and is raised
again. A new parser warning raises `error` with that warning's text,
after the same restore. `views/` rows are left out of `changed` and
`files`. The open view stays on disk: the viewer owns it. When nothing
outside `views/` changed, the result is `refuse("No change.")`, which
for these views is `{"ok": false, "error": "No change."}`. Otherwise
`ids_of(folder)` returns `(addedIds, showIds)` and the result is
`{ok, message, changed, files, addedIds, showIds}` in that order.

What each view still decides:

- Stakeholders runs `identify-stakeholders`, and
  `define-stakeholder-needs` when the edit is about needs or that
  activity already has a state file. `showIds` is the looked-up show
  list, or `addedIds` when that lookup is empty.
- Context runs `define-system-context`. The new id is
  `_ids_for(folder, ["Context::<name>"])`, one lookup shared by
  `addedIds` and `showIds`. The tool reuses a part def another file
  already has, so the id is that lookup, not the guess
  `Context::<name>`.

A body that is not a JSON object is still
`{"ok": false, "error": "Request body must be a JSON object."}`.
An `ActivityFileError` is still that same shape with the error text.
Any other exception still propagates. `stakeholder_edit._err` and
`context_edit._err` stay `model_edit._err` (spec 0131).

## Not in scope

- `activity_files.convert`, and any move of a yaml register into
  `.sysml`. That function is unchanged.
- `element_edit.py`, `model_edit.py`, and the page (spec 0132).

## Tests

- `SharedViewEditTests`
- `StakeholderViewEditTests`
- `ContextEditTests`
- `SingleSourceEditorTests`
- `SingleSourceTests.test_a_second_apply_changes_no_byte`
