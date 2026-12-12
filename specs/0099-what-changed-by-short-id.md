# Spec 0099: What changed matches a short id and names the fields

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-VIEW-057.

REQ-VIEW-057 is the next free view requirement after spec 0096 and
spec 0097 (the highest view requirement there is REQ-VIEW-055). The
attributes this diff reads are written by spec 0098.

## Problem

Changing a requirement from 25 km/h to 45 km/h renamed
`MotorCutOffAt25KmH` to `MotorCutOffAt45KmH`, changed the text, and
dropped the EN 15194 test method. What changed said one element was
added and one was removed.

The snapshot key was the qualified name
(`SystemRequirements::MotorCutOffAt25KmH`), so a new name was a new
element. The snapshot stored only a hash of the element, so even a
same-key edit could only say "details edited". The page (`diffSnapshots`
in `viewer.html`) and `overview.diff` both worked that way. The progress
report uses the Python diff.

An element that is really replaced and given a new id, such as `REQ-2`
in place of `REQ-1`, is still one added and one removed.

## Behavior

- **Key.** An element with a short id that no other element uses
  (`REQ-1`, `NEED-5`) is stored under that id. Any other element stays
  under its qualified name. The entry also records the qualified name,
  so a baseline from before this change, which is keyed by the qualified
  name, still lines up with an element that was not renamed.
- **Fields.** Besides the name, kind, hash and link facts, the entry
  stores the text (at most 300 characters), the attributes, and the
  qualified name. A changed row then lists:
  - `renamed OldName → NewName` when the name changed;
  - `text: "old" → "new"` (the changed span, when either side is long);
  - `verification method removed (test)`, `success criterion added (…)`,
    or `rationale: "old" → "new"`, and the same for the other attributes.
  When those lines are present, the row does not also say "details edited".
  Link changes stay in the context line, as before.
- **Older baselines.** An entry of three items (no facts) or four items
  (no fields) still loads. The diff says where the element sits now, or
  "details edited", and does not invent field lines. An element that
  kept its qualified name is not reported as added and removed.
- **Two copies.** `overview.diff` and `diffSnapshots` in `viewer.html`
  pair rows and build the detail the same way. The What changed list
  prints the detail under the row. The progress report prints it on the
  changed element's line.

## Tests

- `OverviewProgressTests.test_a_renamed_requirement_is_one_change_with_field_detail`
- `OverviewProgressTests.test_an_old_baseline_still_loads_and_lines_up`
- `OverviewProgressTests.test_changes_are_told_in_context`
- `OverviewProgressPageTests.test_the_javascript_diff_matches_the_python_diff`
- `OverviewProgressPageTests.test_a_change_shows_its_detail_lines`
