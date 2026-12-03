# Spec 0029: Fixes from a live run of all seven activities

**Status:** Implemented
**Date:** 2026-12-02

Depends on specs 0026 (seven activities) and 0027 (methods). The test
example is `docs/examples/vaccine-carrier-test-example.md`.

Requirements: REQ-ACTV-016, REQ-ASSIST-021, REQ-ASSIST-022,
REQ-ASSIST-023. Bugs: BUG-034 to BUG-040.

## The run

On 2026-12-02 a new project was walked through all seven activities with
the real assistant (Claude Haiku 4.5 through the provider in `.env`),
over `POST /api/chat`, the route the chat panel uses. The team's side was
played from the test example page and nothing else. Both method changes
of spec 0027 were made: the needs to the five-step method after the needs
were done, and the stakeholders to classify-and-rank at the end.

Result: every activity done, `--check` clean (82 elements), 8 derive
links, 10 refine links, 18 interfaces, one scenario with its view. Seven
defects were found on the way. Each is fixed below with a test.

## What was wrong, and the fix

| Bug | What happened | Fix |
| --- | --- | --- |
| BUG-034 | The assistant said the requirements were recorded, and wrote the tool note "(Updated the model: …)" into its own reply. No tool had run, and nothing was written. | The loop checks every reply. A reply that says something was recorded, saved, written, or updated, in a turn where no tool wrote anything, is sent back once with "no tool wrote anything in this turn: call the tool, or say it was earlier". If the model claims it again, the reply ends with a note from the explorer that nothing was written. A line that copies a tool note is removed from a reply. |
| BUG-035 | Asked to show the activity diagram, the assistant said it was in the explorer. No tool ran and no view existed. | A prompt rule: say something changed only when a tool in this turn did it; when the team asks for something that is not there, call the tool that writes it. BUG-034's check backs it up. |
| BUG-036 | A scenario of six steps needed nine tool calls. The loop stopped after four rounds and replied "I stopped after several tool calls without a final answer", though the work was done. | Eight rounds. When they run out, the model is asked once more, with the tools still in the request, for a short answer that says what changed; a tool call in that answer is ignored. With no text, the reply lists the changes. |
| BUG-037 | A scenario wrote its use case but no view, so the explorer did not show the diagram the team had just described. | `scenarios_apply` writes an activity view for each use case that has none, the file the explorer writes when it opens an activity (name "Activity — <use case>", kind activity). An existing view is left alone. The chat opens the view it wrote. Hosted mode commits activity views with the chat's other writes, and still not the team's other views. |
| BUG-038 | The assistant left out the directions the team had given for the four people on the context, because they were said in an earlier message than the one that confirmed the list. | A prompt rule: an apply replaces the whole list it is given; include every detail the team gave in the conversation, not only in the last message. |
| BUG-039 | The stakeholder register stored `category: null` for every stakeholder without a category. | An unset category is left out. |
| BUG-040 | Re-sending the stakeholder list to add one person dropped the relation, category, description, and interacts of the others when the assistant left them out. Needs were already kept this way. | A field the new list leaves out keeps the stored value. The same holds for a need's primary need, importance, and statement. |

Two smaller changes came out of the run:

- **A refusal reads the request first.** When the local server refused a
  write from another site (spec 0017), it answered without reading the
  body. Closing a socket with unread bytes resets the connection on
  Windows, and the client saw a dropped connection instead of the 403.
  The local explorer and the standalone assistant now read and drop a
  body of up to 1 MB before they refuse.
- **The suite probes the browser.** In a shell where headless Edge exits
  with no output, every DOM test failed on an empty page. The suite now
  renders a one-line page first. If that fails, the DOM tests are skipped
  with a printed notice, as AGENTS.md already advised.

## Not fixed

- The claim check reads the words of the reply. A false claim in other
  words passes. It does catch the forms the assistant used in the run.
- The assistant gave the id of the new view (`activity-runoutreachsession`)
  where the explorer shows its name ("Activity — RunOutreachSession").

## Acceptance criteria

- [x] A reply that claims a write in a turn without one is corrected once,
      then marked. A real write, and a question, are not touched.
- [x] A forged tool note does not reach the team.
- [x] A turn that runs out of rounds ends with the model's summary, or a
      list of the changes.
- [x] `scenarios_apply` writes the activity view once, the chat opens it,
      and hosted mode commits it without the team's other views.
- [x] An unset category is not written, and re-sending a list keeps the
      details left out.
- [x] The local refusal is seen as a 403, not a dropped connection.
- [x] In a shell where Edge renders nothing, the DOM tests skip.
