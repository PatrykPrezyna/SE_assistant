# Spec 0005: Naming a project

**Status:** Implemented
**Author:** System
**Date:** 2026-11-28

Depends on spec 0004 (projects and the insulin-pump example) and on
`docs/adr/0007-git-backed-projects.md`. A project is still a folder
`projects/<id>/` committed with `GitSync`. This spec only adds a display
name.

## Summary

The toolbar shows a project name, and the Projects menu lists those
names, but the name is fixed at creation ("New project", or "Insulin
pump copy" after the example is edited). After this change the person
using the explorer chooses the name when they create a project, and can
rename the project that is open. The folder id stays the same. The name
is metadata in `project.json`, committed the same way as any other save.

The SysML text is not rewritten to match the display name.

## User stories

1. **As someone starting a model**, I want to type a name when I create
   a project, so the Projects menu is not a list of identical
   "New project" entries.
2. **As someone who already has a project open**, I want to rename it
   from the toolbar, so a project created at sign-in does not stay
   "New project".
3. **As someone who edits the insulin-pump example**, I want the copy
   to start with a recognizable name, so I can tell it from an empty
   project and rename it later.

## Acceptance criteria

- [x] The open project's display name is the `name` field in
      `projects/<id>/project.json`. The folder id does not change when
      the name changes.
- [x] Clicking the project name in the toolbar, or **Projects → Rename**,
      asks for a new name and saves it. The Projects menu shows the new
      name. In hosted mode the write is committed with `GitSync`, the
      same path as other project saves.
- [x] **Projects → New** asks for a name in the page's own dialog (not
      `window.prompt`). The field starts as "New Project". The created
      project uses that name.
- [x] A blank name, a whitespace-only name, and a name longer than 80
      characters are refused. Nothing is written in those cases.
- [x] A project created by sign-in, or by starting a local workspace,
      may still be called "New project". Its name in the toolbar can be
      clicked to rename it.
- [x] The first edit of the packaged example copies it into a project
      named "Insulin Pump Example". That copy can be renamed. The
      package files are not modified.
- [x] The packaged example (before a copy) and the repository model stay
      read-only and cannot be renamed.
- [x] No write, delete, or `git add` touches a file outside
      `projects/<id>/`.

## Design

### Display name only

Renaming the top-level SysML package is not part of this change.

An empty project is two packages: `NewProject`, and `NewProjectContext`
which contains `private import NewProject::*;`. The insulin pump is
several packages (`InsulinPumpContext`, `InsulinPumpNeeds`,
`InsulinPumpRequirements`, `InsulinPumpUseCases`,
`InsulinPumpVerification`) that import each other. Views store qualified
names such as `InsulinPumpUseCases::HandleOcclusionAlarm`. Changing the
display name would mean rewriting those references, and a wrong rewrite
would break the model. The folder id is the stable identity; `name` in
`project.json` is what the toolbar and the menu show.

### Create

`POST /api/projects` accepts `{"name": "..."}`. The name is stripped.
If the field is omitted, the project is "New project", which is what
sign-in and a local workspace start already use. If the field is
present, an empty or whitespace-only value is a 400, and so is a name
longer than 80 characters. The handler commits the new folder with the
existing `_saved` path.

The dialog is the viewer's modal (`#modalOverlay`), the same one the
documentation link uses. **OK** with an empty field leaves the dialog
open. **Cancel** and Escape close it.

### Rename

`POST /api/projects/rename` with `{"name"}` renames the project the
request is bound to (the `sx_project` cookie). It rewrites `name` in
that folder's `project.json` and commits that file. The response is
`{id, name, readOnly}`. The page updates the toolbar and the menu
without reloading, so the undo stack stays.

A read-only binding (the packaged example, the repository model) is a
403. Rename does not copy the example; copying still happens on the
first real edit.

### Example copy

`ProjectLibrary.copy_example` sets `name` to "Insulin Pump Example".
The read-only package, before any edit, is still labeled "Insulin pump".

## Non-goals

- Rewriting SysML package names, imports, or view membership to match
  the display name.
- Deleting a project, or giving two people different names for one
  folder.
- A name that is unique across the workspace. Two projects may share
  a display name; the folder id distinguishes them.

## Risks

- A rename that rewrote `.sysml` could break imports and the activity
  view. The rename path writes only `project.json`, and
  `assert_project_file` still refuses anything outside `projects/<id>/`.
