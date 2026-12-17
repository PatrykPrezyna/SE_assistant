# Spec 0119: Show what the views leave out

**Status:** Implemented
**Date:** 2026-12-16

Requirements: REQ-VAL-006. Closes BUG-010 and BUG-063. BUG-059 stays open
for the drawing: such an element is now reported, and still not drawn.

## Problem

A statement that starts with a known keyword and is not drawn disappears
without a message. So does an element with a quoted name that contains a
space (`part def 'Hub motor';`) and one with an unquoted short id
(`part <L1> lamp : Lamp;`). A reader cannot tell that a view is incomplete.

## Decision

- The model JSON has a list of its own, `skipped`:
  `{file, line, word, text}` for each statement that no view can show. It is
  apart from `warnings`: `--check` prints it and its exit code does not
  change, and the assistant is not told about it.
- A statement with a body counts once, for its outermost statement.
- A statement the parser does not recognize at all is in both lists: it is a
  likely mistake, and it is not shown.
- The header shows **n not shown** next to the warnings, in both modes and
  for every view and the Overview. A click lists the statements by file,
  under the sentence "3 statements of the model are not shown in the views."
- Every place in the parser that drops a statement reports it. The test
  `test_every_statement_is_read_or_reported` sends each kind of statement
  through each kind of body.

An unquoted short id is standard, so `part <L1> lamp : Lamp;` is now read and
drawn (BUG-063).

## What does not count

| Statement | Why |
|---|---|
| `import` | says where a name comes from; no model content |
| `//` and `/* */` comments, `comment`, `doc` | text about the model; a doc is on the detail sheet |
| actions, successions, control nodes, guards, `perform` in a lane | an activity view draws them |
| the attribute that declares a guard (`attribute stable : Boolean;`) | the guard is on the arrow |
| `subject` of a requirement | names the system, which the views show |
| `objective` around a `verify` | the line to the requirement shows it |
| attributes `direction`, `kind`, `incidental` of a connection | on the label of the connection |
| `enum def StakeRelation`, `FlowDirection`, `InterfaceKind` | the value lists of the Activity tools; the values in use are shown |
| metadata `StageScenario`, `StageNotRelevant`, `Usability`, `SolutionConstraint`, in use | the Life cycle view shows them (spec 0122) |
| metadata `ResolvedIssue`, `StakeholderReview`, in use | the Review section of the System requirements view shows them (spec 0122) |
| metadata `DeferredStep`, `DeferredConstraint`, in use | records of the Activity tools; the assistant reports them |
| the `metadata def` of each of these | the definitions of the Activity tools; what they define is shown or reported as above |

An enumeration or metadata that a team writes itself does count. So does a
record of the Activity tools that its page cannot show: one inside an
element instead of in a package, or an attribute the page does not know
(spec 0122).

Item flows (`flow`, `in item`, `out item`) count: they are read and not
drawn (spec 0031). A `ref part` with no step counts: it draws nothing.

## Not in scope

- Drawing more constructs.
- An element that the model has and the open view does not include. The
  element tree shows those.

## Tests

`SkippedStatementTests`, `SkippedStatementDomTests`, `TeamRecordTests`.
