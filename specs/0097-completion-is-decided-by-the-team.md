# Spec 0097: Completion is decided by the team

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-ACTV-036, REQ-ASSIST-029.

Fixes BUG-054. Builds on spec 0094 (write each entry as soon as it is
confirmed).

## Problem

Two guided activities told the team they were finished too early.

Define the interfaces reported done while the project had no system
context. The exit rule "every context interaction is assigned" is met
when the list of unassigned interactions is empty. An empty context
makes that list empty, so the rule passed with nothing to check.

Identify stakeholders said the activity was complete, and named the next
one, after the first stakeholder, then kept asking for more. One
stakeholder meets `has-stakeholder`, and spec 0094 applies after every
entry. The closing line was added whenever the reply did not end with
`?`. A question mark earlier in the reply ("Is there anyone else? Tell
me.") did not hold the line back.

The other `bool(something) and not missing` exit rules were checked.
They already fail when the collection they guard is empty (no
stakeholders, no needs, no subsystems, no scenario steps). Only the
context rule guarded the wrong collection: it required subsystems, not
entities.

## Behavior

- **Empty context.** Define the interfaces stays open when there is no
  context register, or the context has no external entities. The report
  says to define the system context first, or to record that the system
  has none. `context: none` on the architecture register meets the rule.
  A context that does name entities is still checked, whether or not the
  note is set: an interaction nobody carries keeps the activity open.
  `interfaces_apply` takes `context: "none"`. A later decomposition keeps
  the note. Status in the state file is unchanged in meaning: it is the
  exit rules, and it still drives the progress marks.
- **Closing line.** "<Activity> is complete. Please read the diagram …
  Next is …" is added only when an apply in the turn reports
  `Status: done` and the team has confirmed the list. Confirmation is
  the apply argument `complete: true`, which every apply tool takes, or
  the team's last message containing complete, that's all, move on, or
  done. The assistant is told to pass `complete: true` only when the
  team has just said the list is finished (or clicked a reply such as
  "That list is complete"). A reply that ends with a question still does
  not get the line (spec 0094). The move-on chip is still offered when
  the state becomes done.
- The stakeholder exit rule stays "at least one stakeholder". Raising
  that count is a separate methodology choice. The closing line no
  longer treats the first entry as the end of the list.

## Tests

- `SystemArchitectureTests.test_empty_context_does_not_finish_the_interfaces`
- `SystemArchitectureTests.test_interfaces_need_every_chunk_and_every_context_interaction`
  (a context that names entities is unchanged)
- `ActivityCompletionTests.test_context_none_through_the_apply_tool`
- `ActivityCompletionTests.test_closing_line_only_when_the_team_confirms`
- `ActivityCompletionTests.test_prompt_and_every_apply_name_complete`
- `WriteAsYouGoTests.test_no_closing_line_while_the_reply_asks_for_more`
