# Spec 0007: Masterclass infusion pump, and a password on Cool Spine

**Status:** Implemented. The Cool Spine lock described below was removed
by spec 0095: the workspace root is not a project, and a hosted project
is locked only by `PROJECT_PASSWORD_<ID>`. The infusion-pump example
stays.
**Author:** System
**Date:** 2026-11-30

Depends on spec 0004 (projects and the insulin-pump example) and on
`docs/adr/0007-git-backed-projects.md`. Specs 0005 and 0006 are project
naming and activity editing. This spec does not change those.

Spec 0011 makes Cool Spine editable and lets another hosted project
use this same lock. The compare, the session flag, and "local mode does
not ask" stay as described here. The menu name is **Cool Spine** even
when the password is unset.

## Summary

Two additions.

1. **Example** offers a second packaged model, the infusion-pump use case
   from Bruce Powel Douglass's SysML v2 Masterclass companion repository
   (Apache License 2.0), file `ch5/InfusionPumpExample.sysml`. The model
   text is that file. An attribution comment was added at the top. No
   other file in that repository is the same pump, so nothing else was
   merged in.
2. In the hosted app, `COOL_SPINE_PASSWORD` locks the workspace-root
   model (the spine-cooling files, shown as Cool Spine). The password is
   never written into the repo. Unset or blank leaves that model
   readable, which is how the service works today.

## User stories

1. **As a learner**, I want the Masterclass infusion pump next to the
   insulin pump, so I can open a published use case without leaving the
   explorer.
2. **As the person who hosts Cool Spine**, I want a password on that
   project, so signing in is not enough to read it.
3. **As someone who already has the password**, I want to type it once
   per session, so I am not asked on every refresh.

## Acceptance criteria

- [x] **Example** is a menu. One choice is still **Insulin pump**. The
      other is **Infusion pump (SysML v2 Masterclass)**.
- [x] The packaged `.sysml` is the published example, plus the
      attribution comment. `NOTICE` and `LICENSE` in the example folder
      name the source, the author, and Apache 2.0.
- [x] `system-explorer --check` reports no warnings for that folder.
- [x] The use case, its subject and actors, and the three states with
      their accept-transitions are visible in the shipped views.
- [x] The example files are package data.
- [x] The first edit in a workspace copies the open example into a new
      project. The package files are not modified.
- [x] When `COOL_SPINE_PASSWORD` is set, hosted mode lists the root model
      as **Cool Spine** with a lock icon. The model, views, layout,
      documentation, and browse listing are not returned, and writes are
      refused, until the password matches.
- [x] The compare hashes both sides. A success sets `coolSpine: true` on
      the signed session cookie. The password is not stored, logged, or
      committed.
- [x] Unset or blank `COOL_SPINE_PASSWORD` leaves the root model
      readable and named **Repository model**.
- [x] Local `system-explorer` does not ask for the password.
- [x] Tests use a dummy password, not a real one.

## Design

### The example

The file is one package, `InfusionPumpExample`. The explorer already
draws part definitions, attributes, item usages, and `subject` / `actor`
associations. Two gaps in the parser were small enough to close:

- An untyped `use case Name { }` (no `def`) is read as a use case, so
  `InfuseMedicationUC` and its actors show up.
- A `state` block with nested states is read as state nodes.
  `entry action` is an attribute on the state. `transition Source accept
  Event then Target` is a transition edge labeled with the event. A
  self-transition is drawn as a loop.

Left unread, and silent, because they are known SysML and not something
the block view can show faithfully:

- `assert constraint`, `assume constraint`, and `require constraint`
  (the power invariant and the objective's pre- and post-conditions).
- `public import ScalarValues::*` and `SI::*`. Attribute types still
  display as `Real`.
- The trailing `view 'Infusion Pump UC View' : DS_Views::SymbolicViews::gv`.
  The explorer's views are the JSON files Context, Infuse medication,
  and Infusion behavior.
- `transition Actions::Action::start then Infusing` (the initial
  transition). It has no source state in this model, so it is not drawn.

`#refinement dependency`, `#derivation connection`, `#trace dependency`,
and `perform` on parts are not in this file. Spec 0013 parses the three
trace forms. Other Masterclass files
(chapter 4 requirements, `UCWithActionsPkg.sysml`) describe other
systems and were not combined.

### The lock

The locked project is the repository model: `.sysml` files in the
workspace root. Hosted mode is the only place the password applies.
`COOL_SPINE_PASSWORD` is read from the environment on each request.

Leaving it unset keeps the current behavior. Locking with no password
would make Cool Spine impossible to open until someone set the
variable, including on a deploy that had not been given the secret yet.
Setting the variable is what turns the lock on.

The prompt is a form on the page. `POST /api/projects/unlock` checks the
password. Both sides are SHA-256 hashed and compared with
`hmac.compare_digest`, so the compare does not depend on the length of
either string. A miss returns 403 and does not set a cookie. A hit
re-signs the session with `coolSpine: true` and the same expiry. The
password is not in the cookie.

Anonymous hosted mode (`ALLOW_ANONYMOUS=1`) has no signed session, so it
cannot record an unlock. While the variable is set, that mode cannot
open Cool Spine.

## Non-goals

- A password on any project other than the workspace-root model.
- Changing the insulin-pump model.
- Rendering constraint expressions or the standard-library imports.
- A state-machine diagram notation beyond state nodes and transition edges.
- Setting the password in the Render dashboard from this change.
