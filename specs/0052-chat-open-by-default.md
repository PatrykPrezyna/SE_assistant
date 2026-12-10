# Spec 0052: Chat open by default, Fit beside it

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-041.

## Problem

The chat is where a project is built, but the page opened with it
closed, so every session started with a click on **Chat**. With the chat
open, **Fit** still fitted the diagram to the whole canvas, and the
right part of the diagram ended up behind the chat panel.

## Behavior

- When the page opens, the chat panel is open, on any screen wider than
  720 pixels. On a narrower screen (a phone) the panel would cover the
  whole page, so it stays closed until **Chat** is pressed.
- Opening the panel this way does not take the keyboard focus: the
  canvas keys (spec 0046) work until the chat is clicked. **Chat** and
  **Close** open and close it as before, and closing it lasts for the
  open page only; the next page open shows it again.
- **Fit** fits the diagram to the canvas the chat does not cover: right
  of the tree when it is open, left of the zoom buttons and of the chat
  when it is open. On an activity diagram the swimlanes are fitted, not
  only the steps, since the lanes reach past them. The same
  area decides whether a diagram opening in a smaller window is cut off
  and has to be recentred or fitted (spec 0041).
- When the canvas beside the chat would be narrower than 240 pixels, the
  chat is not counted, as there is no room to fit anything beside it.

## Out of scope

- Fitting again on its own when the chat is opened or closed. The camera
  stays where it is until **Fit** is pressed.
- Remembering whether the chat was closed.

## Tests

- `ChatOpenByDefaultTests.test_chat_opens_with_the_page`
- `ChatOpenByDefaultTests.test_fit_leaves_room_for_the_chat`
