# Spec 0036: Views keep their members; the tree is read-only

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-VIEW-007, REQ-VIEW-019.

## Problem

A View is made by the method activity that owns it. The stakeholder
view, for example, is meant to show every stakeholder. The explorer let
the user drop a member from a View (right-click **Remove from view**, or
untick it in the element tree), so a View could silently stop showing
what its method put there.

## Behavior

- The element context menu has no **Remove from view** item.
- The element tree is read-only. Each element and package row still has
  a checkbox that shows whether the element (or every element in the
  package) is a member of the active View, but the checkbox is disabled
  and ticking it does nothing.
- Clicking an element's name in the tree still selects it and centers
  the diagram on it. Search and the kind chips still filter the tree.
- The empty-View hint no longer tells the user to tick elements in the
  tree. It says that the method activity that owns the View adds its
  elements, in both Edit and reading mode.
- Unchanged: **Show related** on the context menu still adds elements to
  a View, **Hide connection** still hides a line, and the methodology
  generators still write each View's members. (Spec 0076 later removed
  **Show related**: the generators alone decide a View's members.)

## Tests

- `ViewRenderingTests.test_element_menu_has_no_remove_from_view`
- `ElementTreeRenderingTests.test_tree_checkboxes_are_read_only`
- `ElementTreeReadOnlyTests.test_ticking_an_element_checkbox_changes_nothing`
- `ElementTreeReadOnlyTests.test_ticking_a_package_checkbox_changes_nothing`
- `ViewRenderingTests.test_empty_view_shows_hint`
- `ExpertModeRenderingTests.test_empty_view_hint_points_at_the_method`
