# Spec 0061: A reply button for every option

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ASSIST-025.

## Problem

When the assistant asks a question, the chat shows replies to click under
it. There were never more than three. The prompt asked for "two or three
short replies", the server kept the first three, and the panel kept the
first three again.

So when the assistant listed four or more options to choose from (use
cases, names, methods), some options had no button. The team could click
the first ones and had to type the others.

## Behavior

- When the assistant asks the team to choose from options it listed, the
  replies line has one reply for each option, by its name and in the
  order of the list, and then one way out such as "Something else". No
  listed option is left without a reply.
- A yes-or-no question and an open question keep two or three replies,
  as before. Yes is still first for a yes-or-no question.
- The explorer shows at most eight replies under one message. The
  assistant is told this, and to list at most seven options to choose
  from in one reply, so that the way out still fits.
- A turn that finished an activity still puts the move-on reply first.
  It counts toward the eight.
- The lines under the opening message are unchanged: the server builds
  them from the project's state, at most three (REQ-ASSIST-019).

## Design

- `assistant/agent.py`: `MAX_REPLIES` is 8. The "Replies to click" rule
  in the system message says one reply for each listed option and names
  both limits from that constant.
- `assistant/server.py`: unchanged. `chat_payload` already cuts the list
  at `MAX_REPLIES`.
- `assistant_panel.js`: `stringsFrom` cut every list at three. It now
  cuts at `MAX_CHIPS`, which is 8.

## Not in scope

- Checking in code that the replies match the options in the text. The
  options are free text, so the rule is a prompt rule. The test asserts
  that the rule is in the prompt and that the server and the panel pass
  on every reply up to the limit.
- A different layout for a long list of buttons. They stay one under the
  other.

## Tests

- `AssistantTests.test_every_listed_option_gets_a_chip`
- `AssistantTests.test_replies_line_becomes_chips`
