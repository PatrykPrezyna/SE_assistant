# Spec 0127: Save version sets a baseline, and autosave waits five minutes

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-HOST-027, REQ-HOST-028. It changes REQ-HOST-015 and
REQ-HOST-016.

It changes three sentences of spec 0082: what **Save version** asks for,
what the reminder opens, and when an autosave runs. Pending saves, the
`Autosave` commit, the baseline commit, and shutdown are unchanged.

## Problem

1. **Save version** in the header asked *What did you change?* with an
   empty field, and committed with that message. **Set a baseline** on
   the Overview asks for a name and suggests one (spec 0125). The owner
   wants one way to keep a state of the project: the header button sets a
   baseline, with the same suggested name.
2. Autosave ran on a clock that started with the server, every
   `AUTOSAVE_MINUTES`. A change made a few seconds before the clock
   struck was committed at once, and a session of twenty minutes left
   four `Autosave` commits whose timing had nothing to do with the work.
   The owner wants an autosave only when changes have been uncommitted
   for more than five minutes.

## Behavior

### Save version

- **Save version** (`#saveVersionBtn`, hosted, deferred commits only)
  opens the dialog of **Set a baseline**: the same title, the same field,
  and the same suggested name, `Meeting YYYY-MM-DD HH:MM` in UTC (spec
  0125). The person can change the name.
- OK sets the baseline as the Overview button does
  (`POST /api/overview {"op": "baseline", "name"}`): the baseline file
  and the project's pending files are committed at once as the person,
  as `Set baseline <name>`, and pushed (spec 0082). The official check
  starts (spec 0112).
- It works from any page. The Overview is drawn again only when it is
  open. After the baseline the button loses its dot at once.
- The reminder after `REMIND_MINUTES` of unnamed changes opens the same
  dialog, with a line above the field: how many minutes the project has
  changed without a baseline. Cancel waits another `REMIND_MINUTES`.
- The page no longer asks for a commit message.
  `POST /api/save-version {"message"}` still commits the open project
  with a message, for a script that calls it.

### Autosave

- A project's *pending age* starts with its first save after its last
  commit (an autosave, a baseline, or a named save).
- The timer commits a project when its pending age reaches
  `AUTOSAVE_MINUTES`. A project whose pending saves are younger is left
  alone. Projects that are due at the same moment share one
  `Autosave: N change(s)` commit, as before.
- The timer sleeps until the oldest pending save is due, so the commit
  is made when the five minutes are over, not at the next tick of a
  fixed clock. With nothing pending it wakes once per
  `AUTOSAVE_MINUTES`, which is also when a push that failed is tried
  again.
- A further save while a project is pending does not start the five
  minutes again: the age is that of the oldest pending save.
- Shutdown (SIGTERM) still commits every pending file, whatever its age.
- `GitSync.autosave(min_age=0)` commits everything pending; the timer
  calls it with `min_age=autosave_seconds`.

## Not in scope

- Showing the button in the local tool. There the Overview's
  **Set a baseline** commits and pushes (spec 0085).
- Renaming the button or its id.
- Removing `POST /api/save-version`.
- Waiting until the person has stopped editing for five minutes. The
  age counts from the first pending save, so a long session is still
  autosaved every five minutes.
- Keeping the pending age across a restart. Shutdown commits what is
  pending, so nothing is left to age.

## Tests

- `SaveVersionBaselineTests.test_save_version_sets_a_baseline_with_the_suggested_name`
- `DeferredCommitTests.test_autosave_waits_until_the_changes_are_old_enough`
- `DeferredCommitTests.test_autosave_leaves_a_project_with_newer_changes`
- `DeferredCommitTests.test_the_timer_asks_for_changes_that_have_waited`
