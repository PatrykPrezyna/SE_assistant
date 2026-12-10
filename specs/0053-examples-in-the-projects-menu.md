# Spec 0053: Examples in the Projects menu

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-PROJ-009. It rewords REQ-VIEW-003 and REQ-PROJ-005.
It replaces the **Example** button of specs 0004 and 0007, and the
header order of spec 0050.

## Problem

The header had two buttons that open a model: **Projects** and
**Example**. An example is opened the same way as a project, so the
second button took room in the header without adding a second action.

The **Projects** menu was aligned to the right edge of its button. That
was correct while the button was on the right of the header. Spec 0050
moved it to the left, and the menu then opened past the left edge of the
window: the start of every project name was cut off. A notice under the
header (for example "That view is not in this project.") was also drawn
over the top of an open menu, and the divider inside a header menu was
drawn as a short upright tick instead of a line across the menu.

## Behavior

- The header has no **Example** button. **Projects** is followed by
  **Copy link**.
- The **Projects** menu lists, in this order: **New project** and
  **Rename** (when they apply), the saved projects, then the heading
  **Examples** and the packaged examples (**Insulin pump**, **Infusion
  pump (SysML v2 Masterclass)**). The heading is text, not a choice.
- Choosing an example opens it as before: read-only from the package,
  and in a workspace the first write copies it to a project. The open
  example is marked in the menu the way the open project is.
- The **Projects** menu opens under its button, to the right. Each time
  it opens it is placed so that all of it is inside the window, at least
  8 pixels from every edge: it moves left when it would pass the right
  edge, and it is never moved past the left edge. It is no wider than the
  window. When the list is longer than the room below the header, the
  menu scrolls. It is placed again when the window is resized.
- While a header menu is open (**Projects**, **Display**, **More**), it
  is drawn above everything under the header: the notices, the bars, the
  views panel and the chat. A toast and a dialog stay above it.
- The divider inside a header menu is a line across the menu.
- The page shown when no project is open still lists the examples under
  "Or look at an example".

## Out of scope

- Placing the other header menus (**Display**, **More**) inside the
  window. They are short and are not near an edge.
- The routes. `GET /api/projects` already returns `examples`, and
  `POST /api/projects/example` is unchanged.

## Tests

- `ServerTests.test_toolbar_has_projects_and_no_example_button`
- `ProjectsMenuTests.test_examples_are_listed_in_the_projects_menu`
- `ProjectsMenuTests.test_menu_is_placed_inside_the_window`
