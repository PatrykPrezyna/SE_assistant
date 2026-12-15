# Spec 0112: The official parser checks a project when it is committed

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-VAL-010 (new), REQ-VAL-011 (new), REQ-VAL-003, REQ-VAL-009.

## Problem

The explorer's own parser runs on every load and after every edit, but it is
not a grammar. It can be clean on a model that the OMG pilot parser rejects,
such as a use case with no subject (BUG-062). The official check exists as a
command, so it runs only when someone remembers it.

Running it on every load is too slow: 12 to 20 seconds on the two projects
in `projects/`, and more than 10 minutes on a cold start behind an
antivirus.

## Decision

- **When.** The check starts when a person commits the project with a name:
  **Set baseline** (local and hosted) and **Save version** (hosted). An
  autosave and a single edit do not start it. Locally, Set baseline is the
  only commit the explorer makes; outside a git repository it still names a
  state of the model, so the check runs there too.
- **In the background.** The save answers first and never waits for the
  check, and a failed check never undoes a save.
- **What is checked.** The `.sysml` files as they are at the save, copied to
  a temporary folder. An edit made during the check cannot mix into it.
- **One at a time.** The parser is a Java process, so checks wait in a queue.
  A newer save of the same project replaces the one that is waiting.
- **Where the result is.** A button beside the warning counter:

  | State | Button |
  |---|---|
  | no check since the server started, or turned off | hidden |
  | running or waiting | `SysML: checking…` |
  | passed | `SysML ✓` |
  | problems found | `SysML ✗ 3` |
  | model edited since the check | `SysML: model changed` |
  | parser not installed, or the check did not finish | `SysML: not checked` |

  A click lists the messages with file and line, or says why there was no
  check. Only a finished check with no problem shows the tick.
- **Finding the parser.** `SYSTEM_EXPLORER_SYSML_PYTHON` names the python of
  the environment that has the kernel; `off` turns the check off. When it is
  not set, the conda environment `sysml` is looked up in the usual places.
  On Windows `pythonw.exe` is used when `python.exe` is missing.
- `official_check` gets `--json FILE`, which writes the result for a program
  to read. No file means the check did not finish, whatever the exit code.

## Not in scope

- A commit made outside the explorer, with `git commit`. CI is FEAT-026.
- Checking after each edit by the assistant (ARCHITECTURE.md, Next steps 2).
- Keeping the result when the server restarts.
- Installing the parser in the hosted image. Hosted shows "not checked".

## Tests

- `OfficialCheckOnCommitTests` (queue, states, snapshot, discovery, routes)
- `OfficialCheckButtonDomTests` (the button and its list)
- `DeferredCommitTests.test_save_version_starts_the_official_check`
- By hand: Set baseline on copies of a project, with and without an error,
  against the real parser.
