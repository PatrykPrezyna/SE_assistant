# Spec 0108: A hidden usage loses nothing, and "has type" in the legend

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-VIEW-065 (new); REQ-VIEW-006 (changed); REQ-VIEW-059
(unchanged, now also a notation rule).

## Problem

A review of the notation profile found three things:

1. N4 counted usages and nothing else. `part mainPump : Pump` with its own
   doc or its own `rate = 5` was left out of the tree, and off the diagram
   when `Pump` was there, so the role name and the value could not be seen.
2. The legend said "kind of" for specialization and "is a" for typing. To a
   modeler "is a" is specialization, and to anyone else the two phrases mean
   the same.
3. Standard mode shows a CamelCase name as words (spec 0100). That
   simplifies the drawing, and the profile did not list it.

## Behavior

- A part usage is left out (N4) only when all of these hold:
  - it is the only part usage of its part def in the model;
  - its name is the def's name, ignoring case (`battery : Battery`);
  - it has no short id, no attribute, no parts-compartment line and no `doc`
    of its own.
- Any other single usage is listed in the element tree, and is drawn next to
  its def when both are members of the View.
- The parser keeps the short id of a part nested in a part def
  (`part <'L-1'> lamp : Lamp;`). It used to drop it.
- The legend row of a typing edge reads **has type** (N6). The edge kind and
  the line do not change.
- [NOTATION.md](../NOTATION.md) gets rule N14 for names in words. The
  behavior is that of spec 0100.

## Not in scope

- A warning for a single usage with another name than its def. That is the
  convention linter (REQ-VAL-007).
- Parts nested in a usage's own body. The parser does not read them, so they
  do not keep the usage visible.
- A short id without quotes, such as `<L1>`. It is BUG-063.

## Tests

- `ViewRenderingTests.test_singleton_usage_collapsed_when_def_also_a_member`
- `ViewRenderingTests.test_single_usage_with_its_own_content_is_drawn`
- `ElementTreeRenderingTests.test_tree_lists_a_single_usage_with_its_own_content`
- `ViewRenderingTests.test_legend_lists_only_visible_edge_kinds`
- `NotationProfileTests.test_legend_wording_matches_the_profile`
- `UsageNodeTests.test_nested_usage_keeps_its_short_id`
- `NotationProfileTests.test_collapse_needs_the_same_name_and_no_own_content`
