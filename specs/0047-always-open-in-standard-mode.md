# Spec 0047: Always open in Standard mode

**Status:** Implemented
**Date:** 2026-12-08

Requirements: REQ-VIEW-032. It rewords REQ-VIEW-002, REQ-VIEW-003 and
REQ-VIEW-014, and replaces one sentence of spec 0044 ("a layout that
saved `true` opens in Expert mode").

## Problem

Standard mode is meant to be what a person sees on opening the explorer
(spec 0044). The **Expert** button, though, wrote `expertMode` into the
project's `layout.json`, and the next open read it back. That file
belongs to the project, not to the person: it is committed with the
model, and in hosted mode it is shared by the team. So one click on
**Expert** made Expert mode the way the project opened from then on, for
everyone. The packaged methodology example had been saved that way and
opened with the tree, Save, Revert, Display and More on show.

## Behavior

- The page always opens in **Standard** mode, whatever `layout.json`
  holds.
- **Expert** is a choice for the page that is open. It lasts until the
  page is reloaded or closed. Switching project, and **Revert**, keep
  it, because the page is the same.
- The explorer no longer writes `expertMode`. A value in an older
  `layout.json` is ignored on load and dropped on the next save, like
  the other stale keys (`STALE_LAYOUT_KEYS`).
- The **Expert** button no longer marks the layout as changed: there is
  nothing of it to save.
- `treeOpen` is still saved. It is the state of the tree panel inside
  Expert mode, and it decides nothing about what a person first sees.

## Out of scope

- Remembering Expert mode for one browser (for example in
  `localStorage`). It can be added if opening in Standard every time
  turns out to be a nuisance for the person who builds views.

## Tests

- `ExpertModeRenderingTests.test_standard_mode_by_default_and_hides_the_tree`
- `ExpertModeRenderingTests.test_a_saved_expert_flag_still_opens_in_standard_mode`
- `ExpertModeRenderingTests.test_expert_button_shows_the_tree_and_back`
- `ExpertModeRenderingTests.test_expert_mode_respects_the_tree_open_preference`
- `ExpertModeRenderingTests.test_toggle_button_present_and_reflects_state`
- `ExpertModeRenderingTests.test_expert_mode_is_not_written_to_the_layout`
- `LayoutSaveTests.test_save_drops_stale_layout_keys`
