# Spec 0087: The requirements view is a table

**Status:** Implemented
**Date:** 2026-12-11. Spec 0122 added the section Review below the table of
the System requirements view.

Requirements: REQ-VIEW-053.

## Problem

The System requirements view drew each stakeholder need beside the
requirements derived from it: two columns of boxes joined by derive
lines. The Traceability view draws the same needs, requirements and
lines, with the stakeholders, satisfying elements and verification
added. The owner saw almost the same diagram twice. A list of
requirements reads better as a table: ids, names and text in rows, in
id order.

## Behavior

- A requirements view is any block view whose name or id says
  "requirement" and that is not a traceability view (the same name test
  as the other view kinds). It opens as a table that covers the canvas;
  the views panel labels it **Table**.
- The table shows the view's members, grouped by stakeholder need. A need
  is a member that derives from no other member and that has a member
  derived from it or names a stakeholder. Each group starts with a
  header row: the need's id, name, text, and "Stated by" its
  stakeholders. Under it come the requirements derived from the need,
  through any chain of derivations among the members, one row each: id,
  name and text.
- A need with nothing derived from it says "No requirement is derived
  from this need yet". Members that trace to no need come last, under
  "Not derived from a need".
- Needs, and the rows in each group, sort by id (short name), numbers
  in numeric order (REQ-2 before REQ-10); an element without an id sorts
  by name.
- **Satisfied by** and **Verified by** columns appear only when a row
  has a value. Their entries are plain labels.
- There is no title, description or count above the table: the views
  panel already names the view. The table starts at the top.
- **Folding.** Each need row has a chevron and the number of
  requirements under it. A click on a need row folds or unfolds its
  requirements. **Needs only**, in the table header, folds every need;
  when every need is folded it reads **Show requirements** and unfolds
  them all. From a partly folded table it folds the rest. Folding is not
  saved. A requirement selected from the tree or a search unfolds its
  need.
- **No detail card.** The table opens no detail card, whatever selects
  the element (an exception to spec 0086); one that is open closes when
  the table opens. A click on a row selects the element and marks the
  row; selecting from the tree or a search marks the row and scrolls it
  into view. A click beside the table clears the selection.
- The table moves right of the element tree when the tree is shown and
  left of the chat panel when it is open. The legend, zoom bar,
  empty-view hint and detail card are hidden. The view file is unchanged: its members,
  positions and options are kept, so nothing is lost if the view is
  renamed.

## Tests

- `RequirementsTableTests.test_requirements_are_grouped_under_their_need`
- `RequirementsTableTests.test_only_a_requirements_view_is_a_table`
- `RequirementsTableTests.test_requirements_view_opens_as_a_table`
- `RequirementsTableTests.test_needs_only_folds_every_requirement`
- `RequirementsTableTests.test_the_table_opens_no_detail_card`
