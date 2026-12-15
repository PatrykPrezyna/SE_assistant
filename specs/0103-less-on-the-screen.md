# Spec 0103: Less on the screen

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-VIEW-061, REQ-VIEW-062, REQ-ASSIST-030 (new);
REQ-VIEW-005, -013, -028, -029, -033, -034, -036, -037, -039, REQ-PROJ-013
(rewritten).

## Problem

The page shows more than a person needs. The header says "All changes
saved" all the time, and has a button for something the browser's address
bar already does. The Overview opens with a line of counts, a second way
to a view, five number tiles, and a report button, before it says what to
do next. The chat does not say whether a conversation belongs to a guided
activity.

## Behavior

### Header

- The save status is gone while saving works. When a save fails, the
  header shows **Changes not saved** in red. It stays until a save lands,
  also while the next try is on its way. Its tooltip says how to try again
  (Ctrl+S). An edit the server refuses (a name that is taken, for one) does
  not show it: the reason is shown where the edit was made.
- **Copy link** is gone. The address already names the project and the
  view (spec 0010), so the browser's address is the link.
- **Help** is new, left of **Chat**. It opens a popup with what each
  function does, how to share a view (open it, copy the address), and the
  keys and mouse gestures of spec 0046. **Save version** and **Review** are
  listed only where their button is shown. The popup starts with the
  numbered picture of the page, and a function's row carries its number in
  the picture. A click opens the picture in full size. It is
  `src/system_explorer/user-interface.png`, served at
  `/user-interface.png`; the README shows the same file. The `?` key opens it on every
  page of the project. The **?** on the zoom bar is gone: there is one
  help.

### Chat

- The panel is named **SE Assistant**. The line "Asks, then edits the
  model" is gone.
- Above the messages, one line says what the conversation is:
  **Guided activity: <name>** or **Free conversation**, with a sentence
  that explains it.
  - A conversation starts on the activity its opening message continues or
    offers. With every activity done, it is free.
  - **Start / Continue / Review in Chat** on the Overview makes it that
    activity at once. So does the chip that moves on, or a message that
    asks for an activity by name, when the reply comes.
  - A turn that writes an activity's register makes it that activity.
    Reading an activity's state does not.
  - **Just chat** on the Overview makes it free.
  - The line is stored with the project's transcript. **New conversation**
    starts over from the opening message.
  - The line is hidden while the chat cannot be used.
- The line tells the team where they are. It does not change what the
  assistant is told or may do.

### Overview

- Gone: the line of facts (elements, views, model files, last change, who
  opened the project last), the **Open <last view>** button, and the status
  tiles. The gaps the tiles counted are still listed under **Needs
  attention**, the counts that moved under **What changed**, and who opened
  a project last in the Projects menu.
- Hidden for now: the **Progress report (PowerPoint)** link
  (`SHOW_PROGRESS_REPORT` in `viewer.html`). `GET
  /api/overview/report.pptx` still answers.

## HTTP API

`GET /api/session` and `POST /api/chat` return `activity`, the name of a
guided activity or `""`. For the session it is the one the opening message
is about. For a turn it is the one the team asked for, else the one the
turn wrote to.

## Not in scope

- A hosted push that fails after the save landed still shows no warning
  (BUG-025).

## Tests

- `SaveWarningAndHelpTests`
- `ChatContextTests`, `ChatContextDomTests`
- `OverviewPageTests.test_project_opens_on_the_overview`
- `OverviewProgressPageTests.test_sections_render_for_a_new_project`
- `ViewsPanelTests.test_header_has_no_dropdown_and_chat_and_expert_are_on_the_right`
- `DeepLinkSourceTests.test_the_address_is_the_link_and_history_updates`
