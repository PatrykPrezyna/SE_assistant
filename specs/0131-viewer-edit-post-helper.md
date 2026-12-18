# Spec 0131: One post for a viewer edit

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-VIEW-076.

Simplification review item T2-4. The page posts a model edit, a
stakeholder edit, and a context edit through one helper.

## Problem

`postModelEdit`, the Stakeholders-view write, and the Context-view write
each posted the same way: `fetch` with
`JSON.stringify(typeof withRevision === "function" ? withRevision(body) : body)`,
then `if (res.ok && typeof noteRevision === "function") noteRevision(data)`.
A later change to one copy could drop the revision or skip the note.
`save()` carries a revision too, but that copy is inline on purpose: the
layout-save harness runs `save()` alone.

## Decision

`postEdit(url, body, failureText)` is that post. It is the body
`postModelEdit` already had, with the URL and the fallback sentence as
arguments:

| Caller | URL | `failureText` |
|---|---|---|
| `postModelEdit` | `/api/model/edit` | Could not update the model. |
| `stakeholderEdit` | `/api/stakeholders` | Could not update the stakeholders. |
| `submitExternalEntity` | `/api/context` | Could not update the context. |

What a caller observes:

- The body is `withRevision(body)` when `withRevision` is a function, and
  `body` otherwise. The guards stay, so a slice of `postEdit` still runs
  where those two functions are absent.
- A response with `ok` calls `noteRevision(data)` when `noteRevision` is a
  function. Any other response does not.
- A response that is not ok, or an answer without `ok`, throws. The
  message is the answer's `error`, or `failureText` when that error is
  missing. When the answer has `ask === "system"`, the error carries
  `systemChoices`, so the use-case edit still asks which element is the
  system.
- An answer with `ok` that names a different project returns `null`
  (`switchedAway`). The caller stops, as it did when `postModelEdit`
  returned `null`.
- `postModelEdit` is that call for `/api/model/edit`.
  `commitModelEdit` still asks again with the same body plus `system`.

A refused stakeholder or context edit is reported before a project switch,
the same as a refused model edit. Previously those two writes left the
project first and did not show the refusal. A successful edit that names
a different project still leaves the project and does not go on to reload
the model.

`save()` is unchanged, including the inline revision and the comment that
the layout-save harness runs it alone.

## Not in scope

- `POST /api/activity`. `activityEdit` asks which element is the system
  before it treats an error, and it writes the activity hint instead of
  throwing. That is not this helper.
- Undo's `restore_files` post, the overview post, and the other posts.
  They do not throw `failureText`.
- `save()`.
- Moving registers from yaml into `.sysml` (spec 0113).

## Tests

- `ViewerEditPostHelperTests.test_the_three_writes_share_post_edit_and_save_stays_inline`
- `ViewerEditPostHelperTests.test_a_sliced_helper_posts_the_revision_and_reports_a_refusal`
- `StakeholderBarDomTests.test_connect_click_sends_one_stakeholder_and_one_need`
  still runs the stakeholder slice, which now calls `postEdit` only from
  `stakeholderEdit` (the test replaces that function).
