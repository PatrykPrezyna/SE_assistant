# Spec 0033: New Display defaults

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-VIEW-006, REQ-VIEW-017.

## Problem

Most Views were saved with edge labels turned on by hand, and the
stakeholder and requirement Views also turned docs on and parts off.
The defaults did the opposite, so every new View started in the wrong
state.

## Behavior

The Display menu defaults (`DISPLAY_DEFAULTS` in `viewer.html`, and the
menu's initial check marks) are:

| Option | Default |
|--------|---------|
| attributes (`attrs`) | on |
| parts (`parts`) | off |
| «part def» keywords (`keywords`) | off |
| edge labels (`edgeLabels`) | on |
| package paths (`packages`) | off |
| docs on node (`docsOnNode`) | on |

- A View whose `options` leaves a key out uses the default for that key.
  A View that saved a value keeps it.
- The methodology generators (`context_diagram.py`,
  `stakeholder_analysis.py`, `system_architecture.py`,
  `system_requirements.py`) write `options: {}` for a View they create,
  so it follows the defaults. A View that already exists keeps its saved
  options, as before.
- Every View in `methodology/example/views/` saves these values.
- The published Viewer has no Display menu and is unchanged.

## Tests

- `NotationProfileTests.test_display_defaults_match_the_profile`
- `NotationProfileTests.test_methodology_views_follow_display_defaults`
- `ViewRenderingTests.test_edge_labels_shown_and_parts_hidden_by_default`
