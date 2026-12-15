# Spec 0105: The models pass the official parser, and no example ships

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-ACT-010 (new), REQ-VAL-009 (new), REQ-VAL-003,
REQ-SYSREQ-002, REQ-ASSIST-009, REQ-PROJ-004, REQ-PROJ-009 (changed),
REQ-PROJ-005 (withdrawn). Closes most of BUG-062.

## Problem

`--check` was clean on the Smart Bread Maker and the vacuum cleaner, and the
OMG pilot parser rejected both. Two causes:

1. `official_check` sent one file at a time, in name order. A reference to a
   later file did not resolve. Two files that refer to each other (the use
   cases and the stakeholders) could not pass in any order.
2. The files had real defects, written by this tool:
   - `if` / `else` after the succession that leads to the `decide`;
   - `Boolean` with no `ScalarValues` import, `#derivation` with no
     `RequirementDerivation` import, `#refinement` with no `ModelingMetadata`
     import;
   - a requirement with a `stakeholder`, and a use case with an `actor`, and
     no `subject` before it;
   - a type from another package used through that package's private import.

## Decision

- `official_check` sends the folder as one text and reports each message with
  the line in its own file.
- The explorer reads guards right after `decide x;`. The older place is still
  read.
- The activity editor writes the guards right after their `decide`, and adds
  `private import ScalarValues::*;` when the file uses `Boolean`.
- The stakeholder and system requirement scripts write the imports, and a
  `subject system : <System>;` in each stakeholder need.
- Both projects are corrected the same way. The system is the `subject` of
  each use case. The subject is written first, so its lane is now the first
  column; the saved activity views have the two columns swapped to match.
- No example model ships. `bundled_examples()` is empty, so the Projects menu
  and the project list show no Examples heading. Opening or copying an example
  by its old id is refused. What the tool does with a listed example
  (read-only, copied on the first write) is unchanged.

## Not in scope

- A use case the activity editor creates still has actors and no subject.
  The editor does not know which lane is the system. Stays in BUG-062.
- `methodology/example` stays: it is the fixture of the methodology tests.
  Its `scenarios.sysml` has that one remaining error.

## Tests

- `ActivityDirectEditTests.test_guards_are_read_and_written_right_after_their_decide`
- `ValidatorModuleTests.test_official_check_places_each_message_in_its_file`
- `EndToEndFlowTests` (imports and subject in the generated files)
- `ProjectLibraryTests.test_no_example_ships`
- `ProjectsMenuTests.test_no_examples_heading_without_an_example`
- `ProjectServerTests.test_an_example_that_is_not_listed_is_not_found`
- By hand: `official_check` on both projects, and on copies after every
  generated file was written again and a decision was added.
