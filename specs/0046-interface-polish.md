# Spec 0046: Interface polish

**Status:** Implemented
**Date:** 2026-12-08

Requirements: REQ-VIEW-027, REQ-VIEW-028, REQ-VIEW-029, REQ-VIEW-030,
REQ-VIEW-031. It rewords REQ-VIEW-005 (Revert asks in the page).

## Problem

A pass over the explorer as a first-time user found these:

- Every control looked the same and none answered the pointer or the
  keyboard: no hover, no focus ring, no primary action. Menus, dialogs
  and the right-click menu still had the older square style, and dialog
  buttons were unstyled browser buttons.
- **Fit** was drawn at the size of the **+** and **−** glyphs, the
  current zoom was not shown anywhere, and the wheel zoomed by a fixed
  step per event, so a trackpad zoomed far too fast. Nothing stopped a
  zoom from running away to a dot or to one letter.
- There were no keys for zoom, and no key to delete what is selected.
- A short message ("Link copied", "reverted") replaced the save-status
  word for a moment. It was easy to miss, and it hid the status.
- **Revert**, **Delete view** and **New conversation** asked through the
  browser's own `confirm()`. Some embedded browsers block that dialog and
  answer "no", so the command did nothing there.
- An empty project said "Open Chat to start" in a box that could not be
  clicked.
- The detail sheet spanned the whole window. On a desktop that is a
  line of text 1400 pixels long over the bottom half of the diagram.
- While a **Connect** was waiting for its second click, only the small
  hint in the bar said so.

## Behavior

### One look for the controls

- Colors, radii and shadows are CSS custom properties on `:root`.
- Buttons in the header, the edit bars, the zoom bar, the menus and the
  dialogs share one style, with a hover state, a pressed state and a
  focus ring on keyboard focus (`:focus-visible`).
- A dialog's confirming button (`#formOk`, `#docOkBtn`, `#confirmOk`)
  and **Chat** are drawn as the primary action. A confirm that deletes
  is drawn in the danger color.
- The save status is a pill with a dot: green saved, blue saving, amber
  unsaved, red error. The words are unchanged.
- An element answers the pointer (a heavier outline on hover) and a
  selected element or connection has a soft halo as well as its color.
- The header's contents and their ids are unchanged.

### Zoom

- The zoom bar shows the zoom as a percentage (`#zoomLevel`). A click on
  it sets 100 % around the centre of the visible diagram.
- Zoom is kept between 10 % and 400 % (`ZOOM_MIN`, `ZOOM_MAX`), for the
  wheel, a pinch, and the buttons alike.
- The wheel zooms in proportion to how far it turned (`wheelFactor`):
  one notch of a mouse wheel is about 16 %, and the small steps of a
  trackpad add up to the same total instead of 10 % per event.
- **Fit** is drawn at label size.

### Keys

Outside a text field, and with no dialog open:

| Key | Does |
|---|---|
| `+` or `=` | zoom in |
| `-` | zoom out |
| `0` | fit the whole diagram |
| `1` | 100 % |
| `Delete` or `Backspace` | delete the selected activity step, or the selected stakeholder connection |
| `?` | list these keys |

`Delete` does what the bar's **Delete** and **Delete connection**
buttons do, under the same conditions, and nothing when neither applies.
The **?** button on the zoom bar (`#helpBtn`) opens the same list.
`Esc` also closes an open header menu. Ctrl+S, Ctrl+Z and Ctrl+Shift+Z
are unchanged.

### Messages

- A short message is a toast (`#toast`, `role="status"`) at the bottom
  of the diagram for about two and a half seconds. The save status keeps
  its own word.
- **Revert**, **Delete view** and **New conversation** ask in the page's
  own dialog (`askConfirm`). Cancel, Esc and a click outside all mean
  no. Enter confirms. `viewer.html` makes no call to the browser's
  `confirm()`. The chat panel script asks through the page's dialog when
  the page has one, and through the browser otherwise.

### Empty project

- The empty-project hint has an **Open Chat** button (`#emptyChatBtn`)
  that opens the chat panel. The hint of an empty view in a project that
  has elements has no button.

### Detail sheet

- In a window at least 900 px wide the detail sheet is a card 420 px
  wide at the bottom right, left of the chat panel when that is open.
  It still takes at most half the height. A narrower window keeps the
  full-width bottom sheet.
- **+** and **−** keep the whole canvas as their anchor while the sheet
  is a card.

### Connect

- While **Connect** waits for its second click (activity view or
  Stakeholders view), elements show a crosshair pointer and the bar's
  hint is drawn in the accent color (`body.connecting`).

## Out of scope

- The published Viewer (`publish_viewer.html`) keeps its own style. Its
  **Fit** label had the same size defect and is fixed with it.
- A dark theme.
- New editing commands (FEAT-046).

## Tests

- `InterfacePolishTests.test_page_ships_the_polish_chrome`
- `InterfacePolishTests.test_zoom_is_clamped`
- `InterfacePolishTests.test_wheel_zoom_follows_the_wheel_distance`
- `InterfacePolishTests.test_zoom_readout_follows_the_camera`
- `InterfacePolishTests.test_shortcut_keys_map_to_actions`
- `InterfacePolishTests.test_flash_is_a_toast_and_leaves_the_status`
- `InterfacePolishTests.test_confirm_dialog_resolves_yes_and_no`
- `InterfacePolishTests.test_viewer_never_calls_the_native_confirm`
- `InterfacePolishTests.test_empty_project_offers_open_chat`
- `RevertTests` (the confirm is now `askConfirm`)
