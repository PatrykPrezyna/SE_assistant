# Spec 0060: The assistant challenges an open answer

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ASSIST-024, REQ-SYSREQ-001.

## Problem

In a first real conversation the assistant asked what the system should
do to satisfy a need. The team answered "autonomously, lets say 30 min
for a typical classroom". The assistant wrote the requirement from those
words at once and went on to the next need. Nobody had said what a
typical classroom is, so the requirement could not be tested.

The assistant recorded what it was told. A reviewer would have asked.
The same happens in every activity: a stakeholder called "the users", a
step with nobody to do it, a need that names a solution.

## Behavior

### In every activity

- Before the assistant repeats an answer back for confirmation or passes
  it to a tool, it reads the answer as someone outside the team would.
  If something is left open, it names that and asks about it. It does
  not treat the answer as settled.
- What it looks for: a word two people could read differently (typical,
  normal, quick, easy, safe, most); a number without a unit or without
  the conditions it holds under; a scope that was not said (which users,
  where, when, how often); a statement nobody could check; a solution
  where a need or a property was asked for; an answer that contradicts
  what is already in the project.
- One open point at a time, the one that matters most first. The
  assistant asks what the team means and does not fill the gap with a
  value of its own. It may say what kind of answer would close the point
  (an area, a duration, a count).
- One of the replies to click lets the team keep the answer as it is.
- The assistant pushes once on each point. When the team answers, it
  uses the answer. When the team keeps the answer as it is, the
  assistant keeps their words, says in one line what stays open, and
  goes on. It does not raise that point again and does not hold back an
  apply because of it.
- When a check or an apply reports a hint or a wording note, the
  assistant tells the team which entry it is about and why, and asks
  whether they want to change it. A hint still does not keep an activity
  open.

### How strict, by activity

- **Define system requirements.** Before the assistant proposes the
  sentence, the answer has to pass one question: could two people run
  the same test on it and agree on pass or fail? Every term needs a
  meaning that can be observed or measured, and every number its unit
  and its conditions (the size of the job, the starting state, the
  environment). A requirement the team keeps open is still written, in
  their words, and the assistant says that it cannot be verified yet.
- **Define stakeholder needs.** A need may stay in the stakeholder's own
  loose words. The assistant challenges a need that names a solution,
  hides two needs, or does not say why the stakeholder cares. It does
  not ask for numbers or test conditions there.
- The other activities follow the general rule.

### Hints on system requirements

`system_requirements.py` adds `normal`, `typical`, and `usual` to the
vague words it reports as hints. Each stands for something the
requirement does not say. A hint does not change the exit code.

## Not in scope

- Refusing an apply because of an open term. The team decides; the
  assistant asks once.
- Checking in code that the assistant asked. The behavior is a prompt
  rule; the test asserts that the rule is in the prompt.

## Tests

- `LiveRunFindingTests.test_prompt_tells_the_assistant_to_challenge_an_open_answer`
- `SystemRequirementsTests.test_a_term_nobody_defined_is_a_hint`
