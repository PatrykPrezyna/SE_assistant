# Spec 0080: Ask the name when a project link opens

**Status:** Implemented. Spec 0095 removed the workspace-root project this
spec called Cool Spine. An example and a single-model folder still do
not ask for a name.
**Date:** 2026-12-10

Requirements: REQ-PROJ-013.

## Problem

The author sends each reviewer of the expert review (thesis, Chapter 7
and Appendix B) a link to a project, `/?project=<id>`. The page opens
the project at once. The author cannot see who opened which project,
and so who is working on it now. Hosted guest sign-in asks for a name
once a week per browser, and the local tool asks nothing. Neither
records the name on the project.

## Behavior

- When the page is opened from a link that names a project
  (`?project=<id>` in the address the browser loaded), and that project
  is a saved project of the workspace (not an example, not Cool Spine,
  not locked), the page asks for the person's name before it shows the
  project.
- The prompt is a screen of its own, like the password screen. It has
  one field, **Your name**, and **Continue**. It cannot be dismissed: an
  empty name is refused with "Enter your name."
- The field is filled with the name this browser gave last
  (`localStorage`), or with the name of the hosted session when there is
  none.
- A tab asks once per project (`sessionStorage`). A reload of that tab,
  or a later switch back to the project, does not ask again. Opening a
  project from the Projects menu, or creating one, does not ask.
- **Continue** posts the name to `POST /api/projects/presence`. The
  server records it in the project's `project.json`:

  ```json
  "people": [
    {"name": "Anna Example", "first": "2026-12-10T14:02:11Z",
     "last": "2026-12-10T15:40:03Z"}
  ]
  ```

  The same name (case ignored) updates `last`. A new name is added.
  The list is ordered by `last`, newest first, and holds at most 50
  names. The name is cleaned like a guest name: no control characters,
  `<`, `>` or `"`, white space collapsed, at most 60 characters.
- In hosted mode the change to `project.json` is committed and pushed
  like any other project save, as the signed-in user, with the message
  `<name> opened the project`.
- `POST /api/projects/presence` on an example, on Cool Spine, or in a
  single-model folder records nothing and answers
  `{"recorded": false}`. On a locked project it answers like every other
  locked request. A blank name is refused with 400.
- `GET /api/projects` lists `people` with each saved project. The
  Projects menu and the project list show, under the project, who opened
  it last and when ("Opened by Anna Example · 2026-12-10 15:40"). The
  Overview adds "opened by Anna Example 5 min ago" to its facts.

## Not in scope

- The name is not a sign-in. It is not checked, and it does not change
  who the hosted commits are authored by.
- The page does not track who has the project open at this moment. "Who
  is working on it" is the person who opened it last, with the time.

## Tests

- `ProjectLibraryTests.test_record_person_adds_and_refreshes_a_name`
- `ProjectServerTests.test_presence_records_the_name_in_project_json`
- `ProjectServerTests.test_presence_records_nothing_for_an_example`
- `ProjectCloudTests.test_presence_is_committed`
- `NameOnLinkDomTests.test_a_project_link_asks_for_the_name_first`
