# Spec 0085: A baseline set in the local explorer is committed and pushed

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-PROJ-014.

## Problem

Set baseline on the hosted site commits and pushes (spec 0082). The
local explorer only wrote the baseline file, so a baseline set on the
owner's machine left no commit, and the hosted site and teammates did
not get it.

## Behavior

- When the local explorer (`system-explorer`, not hosted) sets a
  baseline and the workspace is in a git repository, it commits the
  project's whole folder (`projects/<id>/`) with the message
  `Set baseline <name>`, with the person's own git identity and hooks,
  and then runs `git push` for the current branch (with `-u origin
  <branch>` when the branch has no upstream yet).
- Only that folder is committed (`git commit -- <folder>`). Other files,
  staged or not, stay as they are. For the workspace-root model only
  the files written are committed; the whole repository never is.
- A push also sends the branch's earlier local commits, as `git push`
  does.
- A project with nothing new since its last commit makes no commit.
- Git never waits for a password (`GIT_TERMINAL_PROMPT=0`, 60 s limit).
  A failed push keeps the commit. The page says *Baseline set, committed
  and pushed*, or *Baseline set and committed. Not pushed: <reason>*, or
  *Baseline set. Not committed: <reason>*.
- Outside a git repository, or with `SYSTEM_EXPLORER_NO_GIT` set,
  nothing is committed (the test suite sets it).
- Other local saves still only write files.

## Tests

- `LocalBaselineGitTests.test_baseline_commits_only_the_project_and_pushes`
- `LocalBaselineGitTests.test_a_failed_push_keeps_the_commit_and_says_why`
- `LocalBaselineGitTests.test_set_baseline_in_the_local_explorer_commits`
- `LocalBaselineGitTests.test_off_outside_a_repository_and_with_the_switch`
