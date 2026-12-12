# Spec 0011: Editable Cool Spine, and a password per project

**Status:** Superseded by spec 0095 for the workspace-root project and
for PeritasAI. The root is no longer listed, hosted startup creates no
project, and the only lock is `PROJECT_PASSWORD_<ID>`. This text is the
record of what shipped before that.
**Date:** 2026-11-30

Depends on spec 0004 (projects), spec 0007 (the Cool Spine lock), and
spec 0010 (deep links). This spec changes two rules those specs stated:
the workspace-root model is no longer read-only, and a hosted project
other than that model may have a password.

## Summary

Two changes in hosted mode.

1. **Cool Spine is editable.** The workspace-root model (the spine-cooling
   files) is listed as **Cool Spine**. A view, layout, or model save
   writes those existing files and is committed and pushed with
   `commit_and_push`, authored by the signed-in user, the same way a
   project save is. The packaged examples stay read-only until the first
   edit copies them. A save still cannot leave the open model folder.
2. **A project can have its own password.** Cool Spine stays locked by
   `COOL_SPINE_PASSWORD`. The project `peritasai` (display name
   PeritasAI) is locked by `PERITASAI_PASSWORD`. The compare, the session
   flag, and the rule that an unset password means unlocked are the same
   for both. Hosted startup creates `projects/peritasai/` when it is
   missing and commits it.

## User stories

1. **As someone editing Cool Spine**, I want a view or model save to
   update the files already in the model repo and to show up as my
   commit, so the hosted explorer and git stay the same model.
2. **As the person who hosts the service**, I want a password on
   PeritasAI as well as on Cool Spine, so signing in is not enough to
   read either one.
3. **As someone who already unlocked one project**, I want the other
   project to stay locked, so one password does not open both.

## Acceptance criteria

- [x] The Projects menu labels the workspace-root model **Cool Spine**.
      It is not labeled "Repository model (read-only)".
- [x] In hosted mode, a view, layout, or model save while Cool Spine is
      open writes files in the workspace root and `commit_and_push`
      commits and pushes them as the signed-in user.
- [x] A save does not write outside the open model folder. A Cool Spine
      save does not write under `projects/`. A project save does not
      write the workspace root. Path traversal is still refused.
- [x] The packaged insulin-pump and infusion-pump examples stay
      read-only until copied. Cool Spine cannot be renamed.
- [x] While `COOL_SPINE_PASSWORD` is set, Cool Spine stays withheld,
      including writes, until the posted password matches. After it
      matches, saves are allowed and committed. Unset or blank leaves
      it readable and writable. Local `system-explorer` does not ask.
- [x] A hosted project listed in the password map, or any other project
      id with `PROJECT_PASSWORD_<ID>` set, uses that same lock. `<ID>`
      is the project id in uppercase with hyphens turned into
      underscores. The map entry wins when both exist.
- [x] The unlock flag is stored on the signed session per project.
      Unlocking one project does not unlock another. The password is
      not stored, logged, or committed. A miss does not set a cookie.
- [x] A deep link (`?project=<id>`) does not bind a locked project and
      does not return its files unless that project's session flag is
      already set. Opening it from the Projects menu still shows the
      password prompt. Local mode does not apply this rule.
- [x] While a password is set and the request has no signed session,
      including anonymous hosted mode, that project stays locked.
- [x] When hosted mode starts and `projects/peritasai/` is missing, the
      server creates an empty `PeritasAI` package and an empty context
      file, names the project PeritasAI, and commits that folder. An
      existing folder is left as it is. Local mode does not create it.
- [x] `render.yaml` lists `PERITASAI_PASSWORD` with `sync: false` and
      no value. Tests use dummy passwords only.

## Design

### Cool Spine writes

The repository binding stays id `repository` and kind `repository`.
Its display name is Cool Spine, and `readOnly` is false, so the menu
does not add "(read-only)".

`_saved` still checks every path before `commit_and_push`:

| Open model | Paths that may be committed |
|---|---|
| a saved project | inside `projects/<id>/` only |
| Cool Spine | inside the workspace root, and not under `projects/` |
| a packaged example | none; the first write copies it |

`commit_and_push` is unchanged. The author is the signed-in user when
there is one. Rename still refuses kind `repository`.

### Passwords

`PROJECT_PASSWORD_ENV` in `app.py` maps a project id to an environment
variable:

| Project id | Variable |
|---|---|
| `repository` (Cool Spine) | `COOL_SPINE_PASSWORD` |
| `peritasai` | `PERITASAI_PASSWORD` |

An id that is not in the map reads `PROJECT_PASSWORD_<ID>`. To lock a
later project without a code change, set that variable in the host
dashboard (Render: add it the same way as the two above, `sync: false`,
and do not commit the value). To give it a friendlier name, add one row
to the map.

The value is read on each request. Unset or blank means the lock is
off. Both sides of a compare are SHA-256 hashed and compared with
`hmac.compare_digest`. A hit re-signs the session with
`unlocked: { "<id>": true }` and keeps flags already on that session.
An older session that only has `coolSpine: true` still counts as Cool
Spine unlocked. The password is not in the cookie.

`POST /api/projects/unlock` checks the project the request is bound to
(the `sx_project` cookie). A project id in the JSON body is ignored, so
a deep link cannot aim the password at a different project.

Local mode (`cloud` is None) never reads these variables into a lock.
Anonymous hosted mode has no session, so it cannot record a flag.

Deep links follow spec 0010: a locked project is not selected from
`?project=`. The cookie or the usual project stays, and the locked
files are not returned. Choosing the project in the menu still sets
the cookie and shows the prompt.

### PeritasAI

On hosted startup, if `projects/peritasai/` is not already a project,
the server writes the same kind of empty project as **New project**,
with the package name `PeritasAI` and the context package
`PeritasAIContext`, and commits it through `commit_and_push`. The
commit has no signed-in user, so it is authored by the System Explorer
bot. The password is not part of that commit.

## Non-goals

- A page for setting or changing the password. The value lives only in
  the host's environment.
- Renaming Cool Spine, or writing its display name into the SysML.
- Making the packaged examples writable in place.
- Creating PeritasAI in local `system-explorer`.
- Putting a password, even a dummy one, in git.
