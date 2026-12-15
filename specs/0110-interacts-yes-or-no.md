# Spec 0110: Interacts reads yes or no

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-VIEW-066 (new).

## Problem

A stakeholder on the diagram shows `interacts : Boolean = true`. That is the
SysML text (spec 0012), and a reader who does not know SysML has to work out
that it answers a yes-or-no question.

## Behavior

- In Standard mode the line reads `interacts: yes` or `interacts: no`.
- In Expert mode it stays `interacts : Boolean = true` or `false`, as names
  stay identifiers there (spec 0100).
- A stakeholder with no `interacts` value shows no line, as before.
- The `.sysml` file and the register do not change.

## Not in scope

- Other Boolean attributes. They are shown as written.
- The What changed list, which names the stored value.

## Tests

- `ReadableNameTests.test_interacts_reads_yes_or_no_and_expert_keeps_the_sysml`
