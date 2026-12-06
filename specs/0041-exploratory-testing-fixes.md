# Spec 0041: Fixes from an exploratory test of the explorer

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-ACT-006, REQ-VIEW-021, REQ-VIEW-022, REQ-VIEW-023,
REQ-VIEW-024, REQ-CTX-009.

## How the test was run

The explorer was started on a copy of `methodology/example` and on an
empty workspace, and driven in headless Edge over the DevTools protocol
at 1400×900, 1280, 1024, 800, and 420 pixels wide. Every view was
opened; the menus, the detail sheet, the warnings banner, the tree
search, and the stakeholders, context, and activity bars were used; a
view was created, renamed, and deleted; undo, redo, and a new project
and the examples were tried. The HTTP routes were also sent empty,
duplicate, and malformed input.

## Defects found and fixed

1. **Deleting an activity step corrupted the file.** When the deleted
   step was the only one in its stakeholder's lane, the lane disappeared
   from the edit, so the old `actor x : X { perform 'Step'; }` statement
   was kept as it was: a `perform` of a step that no longer exists, at
   column 0, and ahead of the other actors, which swapped the lanes. The
   lane now stays as an empty `actor x : X;`, in its place.
2. **A step in a new lane defined the person twice.** `add-action` with a
   lane nobody had yet wrote `part def Visitor;` twice. It is written once.
3. **An apostrophe in a step name changed the name silently.** The file
   cannot hold an apostrophe inside a quoted name, so the writer dropped
   it, but the edit checked and reported the name as typed, and a later
   edit that used that name failed. Every name in an activity command now
   drops apostrophes the same way, so the name checked, reported, and
   referred to later is the one written.
4. **The edit bars covered the element tree.** The activity bar and the
   context bar sat at the bottom-left corner, over the tree and over the
   legend. They now sit right of the tree, and the legend moves up above
   a bar.
5. **The warnings banner covered the tree's search box and kind chips**,
   so the tree could not be searched while warnings were open, and Esc
   did not close it. The banner now starts right of the tree, Esc closes
   it, and a warning that names an element (`(from Pkg::Name)`) selects
   and centres that element when clicked.
6. **Dialogs lost what was typed.** **Add need** focused the "Stated by"
   list, so typing went nowhere; Enter then closed the dialog and the
   error appeared on the bar. Every form dialog now focuses the first
   empty text field, and a missing required field or a refused value
   keeps the dialog open with what was typed and shows why inside it.
   The decision and fork dialogs suggest the lanes already on the
   diagram.
7. **New view and Rename view used the browser's `prompt()`**, unlike
   every other dialog, and accepted a name another view already had.
   They use the same dialog now, and refuse a duplicate name (case and
   surrounding spaces ignored).
8. **A saved camera opened a view cut off.** The camera is a pan in
   pixels, so one saved in a wider window, or with the tree closed, opened
   with elements behind the tree or past the right edge. When opening a
   view leaves part of it out of sight: a diagram that fits at the saved
   zoom is centred, keeping the zoom; one that nearly fits (the saved
   zoom is at most a quarter above the zoom that fits it) is fitted; a
   diagram the user zoomed into stays where it was.
9. **A new external entity landed out of sight.** The bar placed it left
   of the leftmost member, and the context tool placed it on its own
   circle around the default centre, both far from a view the team had
   arranged. The explorer now places a new element beside the others on
   a side that is on screen (left, right, below, above, or else the free
   spot on screen nearest the middle of the diagram), and pans to it if
   it is still hidden. The context tool
   puts a new entity on the circle around where the system is now.

## Usability changes

- The header no longer repeats the view name next to the view dropdown,
  Undo and Redo are icon buttons (named for screen readers), and the
  gap between controls is smaller. The header now fits on one row at
  1400 pixels with Edit on, and at 1280 with Edit off.
- The detail sheet shows a short id as an id (`NEED-1 · «requirement»`),
  not as a second stereotype, and follows the thread: **Stakeholders**
  (who states a need), **Needs stated** (on a stakeholder), **Derived
  from**, and **Derived requirements**.
- A new project opens on an empty Traceability view. Its hint now says
  where to begin: "This project is empty. Open Chat to start with the
  stakeholders." A view that is empty in a project with elements keeps
  the method hint (spec 0036).

## Found, not changed

- `methodology/example` no longer matches its tests: 15 tests fail on
  `main` (BUG-041). The stakeholder register lost NEED-3 and NEED-4 while
  the system requirements still derive from them, and the activities
  carry test steps and lanes.
- After a context or stakeholder edit regenerates a view, the explorer
  saves its own copy of the view's members over the generated file, so a
  member the method dropped stays (BUG-042).
- On a phone with Edit on, the tree takes most of the width.
- A context entity name is turned into an identifier without saying so:
  `123abc` becomes `Abc`.
- **Delete view** also deletes a view a method activity owns; the next
  run of that activity writes it again.

## Tests

`ActivityDirectEditTests.test_delete_last_step_of_a_lane_keeps_the_lane`,
`ActivityDirectEditTests.test_step_in_a_new_lane_defines_the_person_once`,
`ActivityDirectEditTests.test_apostrophe_in_a_step_name_is_dropped_consistently`,
`ContextDiagramTests.test_new_entity_follows_a_moved_system`,
`DetailSheetTests.test_sheet_shows_short_id_stakeholder_and_derivation`,
and `ExploratoryFixesTests` (form dialog focus and validation, view-name
check, camera re-centring and fitting, reveal, placement, the chrome
layout, and the empty-project hint).
