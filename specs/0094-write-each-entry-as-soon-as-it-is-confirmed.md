# Spec 0094: Write each entry as soon as it is confirmed

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-ASSIST-028.

Builds on spec 0089 (the Write to diagram button) and spec 0029 (an
apply replaces the whole list).

## Problem

In a guided activity the assistant goes through a list one entry at a
time: the needs of each stakeholder, the subsystems, the interfaces. The
rules told it to call the activity's apply "only after the team has
confirmed the list", so it waited for the whole list. During a long
conversation the diagram stayed empty, and the team could not see what
had been agreed until the very end, or until someone pressed **Write to
diagram**.

## Behavior

- **Write as you go.** As soon as the team confirms one entry (a
  stakeholder, a need, an entity of the context, a requirement, a
  subsystem, an interface, a product), the assistant calls the
  activity's apply in that same turn, with every entry confirmed so far,
  and then asks for the next one. The diagram grows while the team
  talks. An apply that reports the activity still open is expected while
  the list grows; the assistant does not read out its open exit rules
  after each entry.
- What is written is still only what the team confirmed. Challenging an
  open answer (spec 0060) comes before the write of that entry.
- An apply still replaces the whole list (spec 0029): each write carries
  every entry confirmed so far, with every detail the team gave.
- When the team says the list is complete, the assistant calls the apply
  once more with the whole list and ends that reply without a question.
- **Operational scenarios.** The assistant calls `scenarios_apply` right
  after `edit_activity` adds the use case, so its activity view exists,
  then adds each step as soon as the team confirms it. Each step appears
  on that view. It calls `scenarios_apply` again when the scenario is
  complete.
- **Closing line.** The explorer's closing line ("<Activity> is
  complete. Please read the diagram … Next is …") is added only when the
  reply does not end with a question. A list can meet the exit rules
  after its first entry (one stakeholder, one product); while the
  assistant still asks for more, the line would contradict the reply.
  Chips alone do not hold the line back: a finished activity offers them
  too. The move-on chip is still offered first when the turn finished
  the activity.
- The apply tools' descriptions say the same: call this as soon as the
  team confirms an entry, with every entry confirmed so far.
- The project description is one entry: it is applied once the team
  confirms the draft, as before.

## Tests

- `WriteAsYouGoTests.test_prompt_asks_to_write_each_confirmed_entry`
- `WriteAsYouGoTests.test_no_closing_line_while_the_reply_asks_for_more`
- `WriteAsYouGoTests.test_closing_line_when_the_reply_asks_nothing`
- `WriteAsYouGoTests.test_a_partial_list_is_written`
