# Spec 0106: A shorter Overview, opening message and use-case bar

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-VIEW-063, REQ-VIEW-064 (new); REQ-VIEW-011, -033, -034,
-035, REQ-ASSIST-006, REQ-LINK-002 (rewritten).

## Problem

Spec 0103 took away what nobody needs. What is left still hides the next
step. The chat opens an unfinished activity with every open point, and with
many of them twice. The Overview lists finished activities as large as the
next one, keeps what needs attention at the bottom, and shows a section for
connected models to projects that have none. The use-case view has three
open rows of fields over the diagram, where every other view has one bar of
buttons.

## Behavior

### Opening message

- An open activity is continued in a few sentences: which activity (and the
  method, where there is a choice), how many points are open, the first of
  them, and a question whether to start there.
- A point is one detail of an unmet exit rule, or the rule itself when it
  has no details. Quality hints are not repeated here.
- The assistant still gets the full state with every turn, so it can list
  the rest when asked.

### Overview

- Two or more finished activities are folded into one line, **5 of 8
  activities done**. A click opens it, and it stays open while the page is
  open. The line replaces the count above the list. An optional addition is
  never folded.
- The order is: the product, method progress, **Needs attention**, **What
  changed**, **Connected models**.
- **Connected models** is shown once a model is connected. Until then the
  bottom of the page has two small buttons: **+ Add connected model**, where
  the project can be edited, and **Open in VS Code**, where the folder is on
  this machine.

### Use-case edit bar

- The bar is the toolbar of spec 0057: **Add stakeholder**, **Add use
  case**, **Connect actor**, and the hint. Each button opens a small form.
- **Connect actor** starts with the selected stakeholder or use case filled
  in. It is off while the model has no stakeholder or no use case.
- What is written to the model does not change (spec 0003).

### Names

- The **Chat** button keeps its name while the chat is open. Its pressed
  look and the panel show the state.
- The Views list shows an activity view by the name of its use case. The
  row already says **Activity**. Standard mode shows the name in words, as
  spec 0100 does on the diagram; Expert mode keeps the identifier. The name
  stored in the view file does not change.

## Out of scope

- The assistant's own replies: how long they are is up to the prompt.
- The PowerPoint report, which stays hidden (spec 0103).
