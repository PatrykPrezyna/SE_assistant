# Spec 0127: One answer for the three edit routes

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-CLI-006.

Simplification review item T2-1. No new behavior.

## Problem

`POST /api/model/edit`, `POST /api/stakeholders`, and `POST /api/context`
each answered with the same steps: run the edit, turn a raised error
into a fixed 500 sentence, save the changed paths, and send the result
with the project-switch note. Only the edit function, the 500 sentence,
the stderr prefix, and the default commit message differed. A later
change to one copy could move a status code or skip the note.

## Decision

`Handler._model_edit_route(apply_fn, body, failure_text, default_message, *, log_prefix)`
is the one answer path. Each route still imports its own `apply_edit`
and calls the helper:

| Route | `failure_text` | `default_message` | `log_prefix` |
|---|---|---|---|
| `/api/model/edit` | Could not update the model. | Update model | model edit failed |
| `/api/stakeholders` | Could not update the stakeholders. | Update stakeholders | stakeholder edit failed |
| `/api/context` | Could not update the context. | Update context | context edit failed |

What a caller observes stays as it was:

- A result with `ok` is status 200. A result without `ok` is status 400.
  The body is that result after the project-switch note
  (`_note_switch`).
- A raised edit is status 500. The body is exactly
  `{"ok": false, "error": "<failure_text>"}` with the sentence from the
  table, and stderr still reads `<log_prefix>: <exception>`. Nothing is
  saved. The 500 body does not carry the project-switch note.
- When `ok` is set and `changed` is non-empty, each name is saved as
  `model_folder / name`. The commit message is the edit's `message`, or
  the route's default when that message is missing or empty.
- A body that is not JSON is still refused by `_reject_body`: status
  400 and `{"ok": false, "error": "Request body must be JSON."}`.
- The import of the edit module stays outside the `try`, so a missing
  module is not reported as "Could not update the …". A result that is
  not a dict still raises outside that `try`, as it did before.

## Not in scope

- `/api/overview`, `/api/activity`, and the chat route.
- The edit functions in `model_edit.py`, `stakeholder_edit.py`, and
  `context_edit.py`, and the viewer.

## Tests

- `EditRouteSharedAnswerTests.test_a_raised_edit_is_500_with_the_fixed_sentence`
- `EditRouteSharedAnswerTests.test_a_change_without_a_message_uses_the_default`
- `EditRouteSharedAnswerTests.test_a_refused_edit_is_400_and_a_bad_body_stays_400`
- The routes' existing tests stay: `ModelEditTests`,
  `StakeholderViewEditTests`, `ContextEditTests`, `EditLeaseTests`.
