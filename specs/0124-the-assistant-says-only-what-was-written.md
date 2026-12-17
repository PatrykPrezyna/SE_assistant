# Spec 0124: The assistant says only what was written

**Status:** Implemented
**Date:** 2026-12-17

Requirements: REQ-ASSIST-021 (changed), REQ-ASSIST-038, REQ-ASSIST-039,
REQ-ASSIST-040, REQ-VIEW-072, REQ-VIEW-073.

## Problem

A test of a whole project through the chat found that the assistant said
it had changed the model when no tool had written.

- It said the arrow from Clean UV lamp to Run test cycle was removed.
  `first CleanUVLamp then RunTestCycle;` was still in the file.
- It said REQ-9 was recorded in an earlier turn. It was not. The reply
  then showed the check text: "(Note from the explorer: no tool wrote to
  the model in this turn…)".
- It said a display-signal interface was reversed. The model was unchanged.

The check that sends such a reply back only looks for "recorded",
"written", "updated", and a few words like them. "Removed" and "reversed"
pass. The check also tells the model it may say an earlier turn did the
write. The model does not see earlier tool reports, so it guesses.

The same test found three things on the page.

- Auto-arrange is not offered on the Decomposition view, so a box dragged
  onto another stays there.
- `?view=overview` is treated as the name of a view, and the page says
  that view is not in the project.
- In Expert mode the views panel shows `ProduceDrinkingWater` and breaks
  it before the last word of the identifier.

A reply was sometimes only the line "Updated the model: …". A yes-or-no
question sometimes had no reply buttons, so a reload had none to bring back.

## Decision

### What the assistant may say

1. A reply that says something was recorded, written, updated, removed,
   reversed, disconnected, deleted, or otherwise changed, in a turn where
   no tool wrote, goes back to the model once. The check tells it to call
   the tool now. It does not tell it to claim an earlier turn.
2. If it says so again, the reply the team sees does not repeat the claim
   and does not quote the check. It says that nothing was changed.
3. `disconnect` finds a step by the words the team said. "Clean UV lamp"
   is the step `CleanUVLamp`.
4. A reply that is empty, or that is only the status line, after a tool
   wrote, is replaced with one sentence from that tool's report.
5. A yes-or-no question that has no `[[replies]]` line gets Yes and
   No, change it. Those buttons are what a reload brings back.
6. The prompt lists each requirement and need id with its name and the
   first line of its text. The assistant uses that list. It does not
   pair an id with another requirement's name.
7. Direction on the context is from the system. Water the system sends
   out is `out`. The word "receives" in the other party's sentence is
   not `in`. The tool does not infer a direction the call did not pass.

### The page

1. Auto-arrange is on the Decomposition view. It moves only a box that
   overlaps another, as it does on Context, Stakeholders, and Competitive
   benchmark.
2. `?view=overview` opens the Overview. It does not say the view is missing.
3. The views panel spells an activity in words in Expert mode as well, so
   the name wraps on spaces.

## Not in scope

- A connector label keeps its kind when the item name does not already
  say that word. "Filtered water (material)" says the kind once.
  "Electrical energy (energy)" does not say it twice (spec 0123).
- The Stakeholders view is columns for the classification, the people,
  and the needs. Fit scales that whole diagram. Auto-arrange does not
  pull columns together.
- Undo records a chat turn when that turn's answer lists the files it
  changed. A claim with no write does not. Reloading the page clears the
  list, which is kept in the browser tab.
- The code does not rewrite a direction the assistant already stored.

## Tests

`LiveRunFindingTests`, `StepOrderTests`, `ChatKeepsToTheRecordTests`,
`ReportedViewerBugsDomTests`, `DeepLinkDomTests`.
