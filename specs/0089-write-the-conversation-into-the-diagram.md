# Spec 0089: Write the conversation into the diagram

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-ASSIST-027.

## Problem

The assistant asks before it edits the model. A conversation can agree
on several stakeholders, needs or parts and still leave the diagram
unchanged, because the model is waiting for one more confirmation. The
team had no single action that says "write what we have now", and after
a turn that wrote to another activity's view the canvas jumped to that
view instead of the one the team was looking at.

## Behavior

- The chat panel has an icon button above **Send**
  (`#assistantSync`, inside `#assistantActions`), with the tooltip
  "Write what this conversation agreed into the diagram on screen".
- The button is disabled while a reply is on its way, while the chat
  cannot be used, and while the transcript has no message from the team.
- Pressing it:
  1. saves the open view's unsaved layout;
  2. sends a fixed message as the team's own turn: write the current
     state of the conversation into the model now, with the tools, every
     element and link agreed on and not yet in the model, without asking
     to confirm first; if a detail is missing, write what is settled and
     say what is still open. When a view is on screen (not the Overview),
     the message names it: `I am looking at the "<view>" diagram: show
     the result there.`;
  3. after the reply, reloads the model and shows the result on the view
     that was on screen, even when no tool reported a change. A view the
     turn rewrote is loaded from its file; a Traceability view takes its
     newly computed members. When the turn moved the canvas to another
     view, the canvas goes back to the one that was on screen.
- With the Overview open, the result is shown as after any chat turn.
- A draft in the input box stays there.
- The server and the agent are unchanged: the request is an ordinary
  chat turn.

## Tests

- `ChatSyncButtonTests.test_button_sits_above_send_and_the_viewer_keeps_the_view`
- `ChatSyncButtonDomTests.test_sync_sends_the_request_and_shows_the_view_on_screen`
