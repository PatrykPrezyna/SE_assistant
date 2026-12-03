# Spec 0024: Saves that cannot be half-done or silently lost

**Status:** Proposed
**Date:** 2026-12-01

Fixes BUG-025 and BUG-026. Depends on spec 0015 (prompt saves and the
push on shutdown) and spec 0020 (the chat route knows which files an
activity wrote).

## Summary

Three gaps in how a save reaches the disk and the repo:

1. **A write can be cut short.** Files are written with `write_text` on
   the target. A process that stops mid-write leaves a truncated view,
   layout, model, or register.
2. **Writes and pulls can overlap.** Requests run on threads. Only git
   commands hold `GitSync._lock`. A `git pull --rebase --autostash` can
   run while another request is writing a file, and two requests can
   write the same file at once.
3. **A failed push is invisible.** After two failed pushes the server
   prints a warning. The page has already said **All changes saved**.
   The commit exists only in the container, which Render drops on
   restart.

A fourth gap is a promise in `ARCHITECTURE.md`, principle 3: a
deterministic parser checks every change. The chat route commits
whatever the tools wrote without running the parser.

Requirements: REQ-HOST-011 (a failed push is shown), REQ-HOST-012 (a
save is whole and serialized), REQ-VAL-008 (an assistant write that adds
warnings is not committed).

## Design

**One writer.** New function `system_explorer/files.py`
`write_text_atomic(path, text)`: write a temporary file in the same
folder, flush, then `os.replace`. Every write of a view, a layout, a
`.sysml` file, a register, a state file, and `project.json` uses it.
On Windows `os.replace` fails while another process holds the file
open; retry briefly, then raise.

**One lock around write and commit.** `make_handler` gets a
`save_lock`. Hosted, it is `cloud.sync._lock`, which is already
re-entrant, so a pull cannot start between a write and its commit.
Locally it is a plain lock. Each write route takes it from just before
the first file write until `_saved` returns. The chat route takes it
around the tool loop only, not around the provider call, so a slow model
does not block saves. That needs the tool loop to accept a lock or a
callback; decide when implementing.

**Push state on the page.** `GitSync` records the last push result:
`ok`, `pending`, or `failed` with the time and the first line of the git
error. `GET /api/session-state` (or a field on an existing poll) returns
it. The toolbar shows **Saved here, not yet in the repo** while a push
is pending for more than a few seconds, and **Could not reach the repo:
your last changes are only on this server** when it failed. A failed
push is retried on the next save and on a timer.

**Parser check after an assistant write.** After the tool loop, the
chat route parses the folder. If the warnings grew compared with before
the turn, it restores the files the tools changed, does not commit, and
returns the new warnings to the model as the tool result. Quick-add
already works this way (`model_edit.py`); reuse its before/after
comparison.

## Not in this change

- Merging two people's edits to one view. Last save still wins.
- Running the OMG pilot parser on every save. The check here is the
  explorer's own parser, which is what `--check` runs.

## Acceptance criteria

- [ ] A test interrupts a write (the writer raises after the temporary
      file is written) and the target file still has its old content.
- [ ] A test holds the save lock and shows that a pull waits.
- [ ] A test makes the push fail twice and reads `failed` from the
      state route. The page shows the warning (DOM test).
- [ ] A scripted chat turn that writes a `.sysml` file with an
      unresolved reference leaves the folder as it was and adds no
      commit.
- [ ] No `write_text(` on a model, view, layout, or process file remains
      under `src/`.
- [ ] `KNOWN_BUGS.md` moves BUG-025 and BUG-026 to Fixed.
