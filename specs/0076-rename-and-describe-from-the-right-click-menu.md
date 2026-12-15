# Spec 0076: Rename and describe from the right-click menu

**Number:** This file and `0076-operational-and-other-life-cycle-concepts.md` both use 0076. They were not renamed, so existing links keep working. This file is rename and describe from the right-click menu (REQ-VIEW-049). The other is the life-cycle method on operational scenarios (REQ-ACTV-030).

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-VIEW-049, REQ-VIEW-007 (changed).

## Problem

On an activity diagram a step is renamed where it is drawn. On every
other diagram, renaming an element or changing its description meant
opening the detail sheet and pressing **Edit** (spec 0072). The
right-click menu instead offered **Show decomposition**, **Show usages**,
**Show type**, **Show specializations**, **Show satisfied requirements**
and **Show all related**. Those let the user add elements to a View, but
the method activities decide what a View shows (spec 0036), so the
entries worked against the tool.

## Behavior

- Right-clicking an element on a block View (not an activity View)
  offers **Rename…** and **Change description…** while the project can
  be edited (the same test that shows the sheet's **Edit** button).
- **Rename…** opens a dialog with the name only; **Change description…**
  one with the description only. The field the dialog does not show
  keeps its value. OK sends the same edit as the sheet's **Edit**
  (`edit_element`, spec 0072): the server writes the register or the
  SysML, reruns the activity, moves renamed ids in the views, and Undo
  puts the files back. A refused name keeps the dialog open with the
  reason.
- An element the server will not edit (for example one from a library)
  gets the server's reason as a message; no dialog opens.
- The menu no longer has any **Show …** entry. `relatedIds`,
  `relatedGroups`, `relatedMenuItems` and `usageNodeIds` are removed.
  Elements a View already holds are unchanged.
- The documentation-link entries, **Open activity**, and the
  activity-diagram entries are unchanged.

## Tests

- `ElementMenuTests.test_menu_offers_rename_and_description_and_no_show_entries`
- `ElementMenuTests.test_no_edit_entries_when_the_project_cannot_be_edited_or_on_an_activity`
- `ElementMenuTests.test_each_entry_asks_for_its_own_field`
- `ElementMenuTests.test_one_field_dialog_keeps_the_other_value`
