# Spec 0118: A new use case has the system as its subject

**Status:** Implemented
**Date:** 2026-12-16

Requirements: REQ-ACT-012. Closes BUG-062.

## Problem

A use case made in the tool has actors and no `subject`. The reference
parser rejects it: `Subject must be first parameter`.

Three places write a use case: the activity editor and the chat tool
`edit_activity` (`activity_edit._add_activity`), the button **Add use
case** (`model_edit.add_use_case`), and the chat tool `add_model_element`.

## What the reference parser says

Checked on 2026-12-16 with the pilot parser in the conda env `sysml`:

| Probe | Result |
|---|---|
| use case with an actor, no subject | ERROR `Subject must be first parameter` |
| subject after an actor, or after an `in` parameter | the same error |
| subject after a doc, an attribute, an action or a part | accepted |
| use case with no actor and no subject | accepted |
| use case that specializes one with a subject, with an actor and no own subject | ERROR, the same |
| **nested `use case` with an actor, no own subject** | ERROR, the same. It **needs its own subject** |
| nested `use case` with no actor | accepted |
| **sub-activity (an `action` with steps inside a use case)**, no subject | accepted. It **needs no subject** |
| `subject` or `actor` inside an `action` or an `action def` | ERROR: neither may stand there |
| `ref part x : X { perform step; }` inside an `action` or `action def` | accepted |

So a sub-activity never gets a subject. Its lanes were written as `actor`,
which the parser rejects; they are now `ref part`. The tool writes no nested
use case.

## Decision

### Which element is the system

`system_element.find_system(folder)` looks in this order and stops at the
first place that answers:

1. `system` in `project.json`, when the model defines that part.
2. The type of `part system` in `SystemContext` (context file).
3. The one part of `SystemContext` whose definition is not an
   `ExternalEntity` or a `Stakeholder`. A new context names that part after
   its definition (spec 0121).
4. The same in `OperationalContext` (stakeholder file).
5. The type of the `subject` that the requirements and the use cases share.

A place that names two different elements does not answer. When no place
answers, the tool writes nothing and asks:

- The page shows a dialog, **Which element is the system?**, with the part
  definitions of the model, and sends the same edit again with the answer.
- The chat tool returns the question and the candidates. The assistant asks
  the team and passes `system`.

The answer may be a new name. The tool then adds a `part def` for it. The
answer is not stored in `project.json`: the new subject is in the model, and
rule 5 finds it the next time. An answer that names another element than the
one the model names is refused.

### What is written

- `subject <role> : <System>;` is the first parameter, after the doc. The
  role is the name of the system in lower camel case. A reserved word or a
  role that an actor has becomes `systemOfInterest`.
- The package of every type the use case uses (the system and the actors) is
  imported into the package of the use case when it is another one.
- When the system performs steps, its lane is the `subject`. The lane is
  shown before it has a step, cannot be removed, and is also found under the
  name "the system".
- An edit of a use case that has actors and no subject adds it. When the
  system is one of its actors, that actor becomes the subject, with its role
  and its steps. This holds for the activity editor and for **Connect
  actor**. A rename of an element does not rewrite the use case.
- A use case that nobody edits does not change.
- A use case and a new person get an UpperCamelCase name, whatever was typed
  ("Deliver cooling" becomes `DeliverCooling`). A quoted name with a space
  was written before and never drawn (BUG-059).

## Not in scope

- An edit of a use case empties the sub-activities in it. That was so before
  this work; it is BUG-082.
- A use case written by hand without a subject is not changed. It gives a
  warning (spec 0120).

## Tests

`UseCaseSubjectTests`, `UseCaseSubjectDomTests`,
`ReferenceParserUseCaseTests` (skipped without the parser).
