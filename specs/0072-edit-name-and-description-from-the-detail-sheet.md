# Spec 0072: Edit an element's name and description from the detail sheet

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-047.

## Problem

The detail sheet (the pane a tap on an element opens) shows the
element's name and its `doc`, but only shows them. To fix a typo in a
need or rename a subsystem the user had to ask the chat or edit a file.
Most elements come from a generated file ("Hand edits are overwritten"),
so editing the SysML text by hand is lost the next time the activity
runs.

## Behavior

The detail sheet has an **Edit** button beside the element's name. It
opens a dialog with two fields, **Name** and **Description**, filled
with the current values. OK writes the change; the sheet, the diagram
and the tree show the new name and description. Undo and redo put the
files back; `restore_files` also takes `views/*.json` and `layout.json`
for that, as JSON only.

Where the change is written:

- **The project's system** (the part def `project.json` names): the
  same edit as the chat's `edit_system` (spec 0063). A new name renames
  the project too, and the page reloads.
- **An element in a generated file** (its first line is
  `// Generated from process/<register>.yaml by <tool>.py`): the entry
  of that register with the element's name (and, when the element has a
  short id such as `NEED-1`, that `id`). The description is the entry's
  `text`, `description` or `interaction`, whichever it has (a need or a
  requirement: `text`; a context entity: `interaction`; else
  `description`). A new name also replaces the old name wherever a
  register names it (a need's `also_stated_by`, an interface's
  `from`/`to`, the context entity that reuses a stakeholder's def) and
  in the files a person writes. Then the activities that read a changed
  register and have been run (their state file exists) run again, in
  the handbook's order, so the generated files carry the change. The
  dialog is filled from the register, not from the
  generated `doc`, which can hold more than the entry's text.
- **An element in a file a person writes**: the `doc` comment in its
  declaration is replaced (or added, or removed when the description is
  empty), and a new name replaces the identifier in every `.sysml` file
  of the project, outside comments and strings.

After a rename, the ids in the views and in `layout.json` that named
the element (and the usages the generators derive from it, `Teacher` →
`teacher`) are renamed, so the element keeps its place on every view
and its documentation link.

Refused, with the reason shown in the dialog and nothing written:

- a name that is not a SysML name (letters and digits, starting with a
  letter, at most 80 characters), or that another element already has;
- a description with `/*` or `*/`, or longer than 2000 characters;
- an element defined twice, or not found, in its file;
- a generated element whose register has no matching entry;
- a register the activity's tool refuses, or an edit that adds a model
  warning.

A project that is read-only or locked has no Edit button. The published
Viewer has none.

## Not in scope

- The short id (`NEED-1`) and the kind are not editable here.
- Deleting an element (FEAT-046 still lists it).
- A register is written again from its data: the comment block at its
  top stays, comments inside its lists do not.

## Tests

- `ElementEditTests.test_need_text_edit_writes_the_register_and_regenerates`
- `ElementEditTests.test_rename_in_register_renames_references_and_view_ids`
- `ElementEditTests.test_hand_written_element_doc_and_rename`
- `ElementEditTests.test_refusals_write_nothing`
- `ElementEditTests.test_info_reads_the_register_value`
- `ElementEditTests.test_restore_files_accepts_views_and_layout`
- `ElementEditTests.test_element_info_and_edit_over_http`
- `DetailSheetEditTests.test_sheet_has_an_edit_button` (DOM)
- `DetailSheetEditTests.test_remap_moves_ids_keys_and_hidden_edges` (DOM)
- `ServerTests.test_reader_chrome_matches_the_published_viewer` now looks
  for an Edit mode switch only in the header.
