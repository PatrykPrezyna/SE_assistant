# Spec 0082: Self-contained hosting and deferred commits

**Status:** Implemented
**Date:** 2026-12-10
**Updated:** 2026-12-18 (spec 0127). **Save version** and the reminder
open the Set a baseline dialog and no longer ask for a commit message.
An autosave commits a project once its oldest pending save is
`AUTOSAVE_MINUTES` old, not on a fixed clock.

Requirements: REQ-HOST-015, REQ-HOST-016, REQ-HOST-017.

## Problem

The hosted explorer (Render) cloned a separate model repository
(`cool-spine-model`). Projects made with the local tool live in this
repository's `projects/` folder, so the hosted site did not show them
(the Vacuum Cleaner project was one). The owner wants this repository to
be self-contained: the hosted site serves its projects, and changes made
there come back to it.

Hosted mode also committed and pushed every save. Served from the tool's
own repository, that fills its history with one bot commit per gesture.

## Behavior

### Served from this repository

- `render.yaml` sets `GITHUB_REPO` to this repository and `MODEL_PATH`
  to `.`. The container clones it at startup, so every project under
  `projects/` is in the container. The image itself does not copy
  `projects/`: a frozen copy would go stale, and the server needs a git
  checkout to push changes back.
- The repository root has no `.sysml` file, so there is no root model;
  the menu lists the projects.
- The `buildFilter` already leaves `projects/` out, so the server's own
  commits do not redeploy it.

### Deferred commits (`AUTOSAVE_MINUTES`)

With `AUTOSAVE_MINUTES` set to a number above 0 (render.yaml: 5), a save
no longer commits:

- A save writes the file in the container and records it as pending,
  with the project it belongs to (`projects/<id>/`, or the workspace
  root for the root model) and the save's message. A save that leaves
  the file as committed records nothing.
- Every `AUTOSAVE_MINUTES`, the pending files of all projects are
  committed in one commit, `Autosave: N change(s)`, whose body lists the
  saves' messages and who made them, and pushed. The author is the bot.
- **Set baseline** commits at once: the baseline file and the project's
  pending files, as `Set baseline <name>`, authored by the person, and
  pushes.
- **Save version** (toolbar, hosted only) asks for a commit message and
  commits the project's pending files with it, authored by the person,
  and pushes. When an autosave already pushed the content, the commit
  is empty and carries only the message.
- A project has *unnamed changes* from its first save after its last
  baseline or Save version. Autosave does not end that; a baseline or a
  Save version does.
- When a project has had unnamed changes for `REMIND_MINUTES` (default
  5), the page opens the Save version dialog with a reminder that the
  changes are only autosaved. Cancel waits another `REMIND_MINUTES`.
- On shutdown (SIGTERM), pending files are autosaved and pushed before
  the process exits.
- `GET /api/save-status` returns `{"deferred": bool, "pending": bool,
  "unnamedSeconds": number|null, "remindSeconds": number}` for the open
  project. `POST /api/save-version {"message"}` commits it.
- Without `AUTOSAVE_MINUTES` (or 0), every save is committed and pushed
  as before, and `deferred` is false.

## Not in scope

- The unnamed-changes clock is kept in memory. After a restart it starts
  again from the next save.
- Projects and the root model that lived in `cool-spine-model` are not
  moved here. They stay in that repository.
- Squashing the autosaves into the named commit (that would rewrite
  pushed history).

## Tests

- `DeferredCommitTests.test_saves_are_pending_until_autosave`
- `DeferredCommitTests.test_baseline_commits_the_project_at_once`
- `DeferredCommitTests.test_save_version_names_the_changes`
- `DeferredCommitTests.test_save_version_after_autosave_is_an_empty_commit`
- `DeferredCommitTests.test_unchanged_save_is_not_pending`
- `DeferredCommitTests.test_flush_autosaves_pending_files`
- `DeferredCommitTests.test_immediate_mode_reports_not_deferred`
- `DeferredCommitTests.test_render_blueprint_serves_this_repository`
