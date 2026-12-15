# Spec 0059: Any activity at any time, the benchmark optional, and a free chat

**Status:** Implemented. Spec 0083 later added Describe the project as a
core activity, so the core count is eight and the finished line says
"The eight activities are finished." The "seven" below is the count on
this date.
**Date:** 2026-12-09

Requirements: REQ-ACTV-021, REQ-ACTV-024, REQ-ACTV-025, REQ-VIEW-035,
REQ-E2E-001, REQ-E2E-002.
It changes spec 0042 (where the benchmark sits) and spec 0049 (the
method rows of the Overview).

## Problem

The guided activities ran as a fixed line. The benchmark of competing
products sat between the stakeholder needs and the system requirements,
so a team that did not want a benchmark was stopped there. The Overview
offered the chat only from the first activity that was not done, so a
team could not start a later activity, or go back to a finished one,
from the page. And there was no way in to the chat that was not about
an activity: a team that only wanted to ask something was handed the
current activity.

## Behavior

### The benchmark is an optional addition

- Benchmark competitive products is the last activity in the list and
  is marked optional (`optional: true` in the methodology file and on
  the activity). The seven other activities are the core.
- The current activity, the hand-off after an apply, the opening
  message, and the count of activities ("The seven activities are
  finished") use the core activities only. Finishing the stakeholder
  needs offers Define system requirements.
- When the core activities are done, the opening message and the
  hand-off name the optional additions that are not done, and the
  suggestions offer to benchmark the competing products.
- Finishing the optional benchmark does not offer a next activity: it
  points back at the current core activity, or says the activities are
  done.

### Any activity at any time

- The prompt says the order is a suggestion, not a gate: the team may
  start, continue, review or go back to any activity at any time. When
  the team asks for an activity, the assistant works on that one with
  its tools, even while an earlier one is still open, and says what is
  missing when it needs the output of another (the benchmark rates the
  stakeholder needs).
- On the Overview, every row of Method progress has a chat button:
  **Start in Chat** for an activity not started, **Continue in Chat**
  for one in progress, **Review in Chat** for one that is done. The
  button opens the chat and sends "Let's start <activity>." (continue,
  review). The current activity's button is the highlighted one. While
  the assistant is still answering, or is not available, the sentence
  is left in the input box instead of sent.
- Optional activities are listed under **Optional additions**, marked
  **Optional** until started, and are not counted in "N of 7 activities
  done".

### A free chat

- The last row of Method progress is **Just chat**: "Ask anything,
  outside the activities". Its **Open Chat** button opens the chat and
  puts the cursor in the input box. It sends nothing.
- The prompt says not every message is about an activity: a question,
  an idea or a discussion gets a direct answer, and the assistant does
  not steer back to an activity unless the team asks.

## Not in scope

- A separate transcript for the free chat. It is the same conversation.
- Marking other activities optional. The flag is general; only the
  benchmark carries it.
