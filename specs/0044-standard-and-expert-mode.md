# Spec 0044: Standard and Expert mode

**Status:** Implemented
**Date:** 2026-12-06

Requirements: REQ-VIEW-003, REQ-VIEW-025.

## Problem

The explorer opened in a reading mode. Moving an element, the edit bars
(activity, context, Stakeholders view) and the right-click menu all
waited for the **Edit** button, which also brought in the element tree.
A team member who only wants to arrange the diagram, fix a step or add
a stakeholder had to turn on the same switch that shows the building
controls meant for an expert.

## Behavior

There is no reading mode any more. The page opens in **Standard** mode,
and the header button **Expert** (`#expertBtn`, `aria-pressed`) switches
to **Expert** mode and back. The flag is still `layout.expertMode`; a
layout that saved `true` (Edit on) opens in Expert mode. *(Replaced by
spec 0047: the page always opens in Standard mode and the flag is no
longer saved.)*

Standard mode (the default) offers:

- dragging elements, and the activity direct edits (rename a step in
  place, move it between lanes, reorder it);
- the activity bar, the context bar (**Add external entity**), and the
  Stakeholders-view bar, wherever they apply;
- the right-click menu (open activity, show related elements,
  documentation link, hide connection, delete a stakeholder connection);
- the interview quick-add bar on a use-case view;
- the Chat panel;
- the **view** dropdown, **Copy link**, **Projects**, **Example**, and
  renaming the project;
- **Undo** / **Redo** and the save-status word (writes are automatic);
- pan, zoom, **+** / **−** / **Fit**, and the detail sheet: a tap on an
  element that does not move it opens the sheet on a structure view,
  except on a traceability view. A tap on an activity step renames it.

Expert mode adds the controls marked `expert-only`:

- **Tree** and the element tree panel (still shown only when the tree
  is also open);
- **+** (new view);
- **Save** and **Revert**;
- **Display ▾**;
- **More ▾** (Reload model, Rename view, Delete view, Unhide
  connections).

A View's saved Display options still apply in Standard mode; only the
menu that changes them is hidden.

Switching project does not warn about the chat. Each project keeps its
own transcript in the browser (spec 0015), so switching back to a
project shows its conversation again.

## Out of scope

- Renaming any element and editing its `doc` text from the diagram.
  Today only activity steps can be renamed, and only documentation
  *links* can be edited. A general rename or doc edit has to go through
  the method registers (stakeholders, context) so the next method run
  keeps it; that is a separate spec.
- Deleting stakeholders, needs, or external entities from the diagram.

## Tests

- `ExpertModeRenderingTests.test_standard_mode_by_default_and_hides_the_tree`
- `ExpertModeRenderingTests.test_saved_expert_mode_shows_the_tree_again`
- `ExpertModeRenderingTests.test_expert_mode_respects_the_tree_open_preference`
- `ExpertModeRenderingTests.test_expert_controls_are_marked_expert_only`
- `ExpertModeRenderingTests.test_standard_controls_stay_available`
- `ExpertModeRenderingTests.test_toggle_button_present_and_reflects_state`
- `ExpertModeRenderingTests.test_edit_bars_show_in_standard_mode`
- `ContextEditDomTests.test_context_view_in_standard_mode_shows_the_bar`
- `ServerTests.test_reader_chrome_matches_the_published_viewer`
