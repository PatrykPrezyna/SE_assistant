# Spec 0102: Warn on the dialect the official parser rejects

**Number:** This file and `0102-what-changed-since-last-opened.md` both use 0102. They were not renamed, so existing links keep working. This file is the dialect warning (REQ-PARSE-011), dated 2026-12-14. The other file is the Overview sentence (REQ-VIEW-060).

**Status:** Implemented
**Date:** 2026-12-14

Requirements: REQ-PARSE-011 (rewritten), REQ-PARSE-008 (rewritten),
REQ-ACT-009 (new). Closes BUG-004 and FEAT-018 for what the pilot parser
rejects. Files BUG-062 for what this work found.

## Problem

The explorer reads three spellings that BUG-004 and FEAT-018 call
non-standard, and says nothing about them. A team that writes them gets a
clean `--check`, then fails the official parser later.

1. `actor def X { … }`.
2. An unquoted hyphenated satisfy reference, `satisfy REQ-201;`.
3. The older swimlane block, `perform action <name> { … }`, with
   `perform <name>.<step>;` in each role.

## What the official parser says

Before writing the rule, each construct was sent on its own to the OMG
pilot parser (`python -m system_explorer.official_check`, conda env
`sysml`, 2026-12-14):

| Probe | Pilot parser |
|---|---|
| `actor def Clinician;` | ERROR `mismatched input 'actor'` |
| `satisfy REQ-201;` | ERROR `no viable alternative at input '-'` |
| `satisfy R1;` and `satisfy quick;` | OK |
| `perform action run { … }` in a part def, with `perform run.stepOne;` in each part | OK |
| The same block in a use case def, with `subject … { perform go.x; }` and `actor … { perform go.y; }` | OK |

Constructs 1 and 2 are rejected. Construct 3 is accepted: a
`perform action` usage and a `perform a.b;` feature chain are standard
SysML v2. Only the explorer's reading of them as swimlanes is its own.

## Decision

- Constructs 1 and 2 warn. They are still read as before, so an existing
  project draws the same diagram.
- Construct 3 does not warn. A warning that called it non-standard would
  be false, and `--check` would fail on a model the official parser
  accepts. The documents that said the official parser rejects it are
  corrected.
- Nothing is migrated. The parser never rewrites a file.

## Behavior

### The warning

A warning goes into the model's `warnings` list through the same `warn`
call an unresolved reference uses. So it is in `GET /api/model`, in the
toolbar count, in `--check` output (which then exits nonzero), and in the
result of an assistant tool that writes the model when the write adds it
(spec 0067, `run_tool`). Each warning starts with the file name, then the
line of the statement in that file.

`actor def` (also `abstract actor def`, with or without a short name or a
body):

```
<file>: line <n>: 'actor def Operator' is not standard SysML v2. Write 'part def Operator' and use it in a use case as 'actor operator : Operator;' (or 'subject operator : Operator;').
```

The role name is the definition name with its first letter in lower case.
The node is still made, with kind `actor def`.

Unquoted satisfy reference with a hyphen (also `satisfy requirement …`
and `… by …`):

```
<file>: line <n>: 'satisfy REQ-201' is not standard SysML v2. Write "satisfy 'REQ-201';" (a name with a hyphen must be quoted).
```

In a qualified reference, each segment that has a hyphen is quoted
(`Reqs::REQ-201` becomes `Reqs::'REQ-201'`). The satisfy edge is still
made.

### Line numbers

Each block from the scanner keeps the line its statement starts on. Text
the parser replaces before scanning keeps its line count. A `doc` and a
block comment already did. A `comment … about … /* … */` and a
double-quoted string now do too.

### Stays the same

- `satisfy 'REQ-201';`, `satisfy R1;`, `satisfy Reqs::Fast;`: no warning.
- `part def X` used as `actor x : X;` or `subject x : X;`: no warning.
- `perform action <name> { … }` and `perform <name>.<step>;`: read as
  before, no warning (REQ-PARSE-008).
- `use case useDiagram`: still skipped with no warning.
- Every other warning keeps its text.

### What the tool writes

A search of `src/` found no writer of `actor def`, of an unquoted
hyphenated reference, or of a `perform action` block. Stakeholders are
written as `part def` in the Context file, and every name is passed
through `q()`, which quotes a name that is not a plain identifier.

The activity editor (`activity_edit._rewrite_definition`) rewrites a use
case that holds an older `perform action` block into the standard form.
Two defects showed up there, and are fixed (REQ-ACT-009):

- A `subject` or `ref part` role was kept word for word, with its
  `perform go.x;` lines, which now pointed at a block that was gone.
  A second `actor` of the same name was added for the same lane. Now the
  role is written once, with its own keyword, and `perform x;` in the
  standard form.
- Every `perform action` block in the use case was dropped, even ones the
  edit was not about. Now only the block being edited is dropped. Another
  block stays as the user wrote it.

## Not in scope

- `verify REQ-201`, and `#derivation`, `#refinement`, `#trace` references
  with an unquoted hyphen. The same regex accepts them. Filed with BUG-062.
- The activity editor writes a decision's `if … then …;` and `else …;`
  after a `first … then decide1;` succession. The pilot parser rejects
  that (`mismatched input 'then' expecting '?'`); it accepts the guards
  right after `decide decide1;`. A new use case def with actors and no
  subject also fails (`Subject must be first parameter`). Both are
  BUG-062. The packaged insulin pump fails on the first one.
- Docs on steps, and anything else inside a role the editor writes again,
  are dropped when the editor rewrites an activity, in either spelling.
  That was already true for an actor. A `subject` or `ref part` lane is
  now written again the same way, so a `doc` inside one is dropped too.
  Not changed here.

## Tests

- `DialectWarningTests.test_actor_def_still_parses_and_warns_with_part_def`
- `DialectWarningTests.test_unquoted_hyphen_satisfy_still_parses_and_warns_with_quotes`
- `DialectWarningTests.test_qualified_hyphen_satisfy_quotes_the_segment`
- `DialectWarningTests.test_perform_action_block_still_parses_without_warning`
- `DialectWarningTests.test_standard_forms_give_no_warning`
- `DialectWarningTests.test_line_numbers_survive_strings_and_about_comments`
- `DialectWarningTests.test_check_prints_the_dialect_warning`
- `DialectWarningTests.test_writing_tool_reports_the_dialect_warning`
- `StandardActivityTests.test_editing_an_old_block_keeps_the_subject_once`
- `StandardActivityTests.test_editing_one_old_block_keeps_the_other`

Existing tests that used `actor def` or `satisfy R-1` and expected no
warnings now use the standard spelling, or expect the warning.

## Limitation

The check reads the explorer's own parse, not the grammar. A construct the
explorer skips as a known keyword is not checked. The official parser is
still the conformance check (REQ-VAL-003).
