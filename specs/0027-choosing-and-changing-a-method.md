# Spec 0027: Choosing a method, and changing to a more comprehensive one

**Status:** Implemented
**Author:** Patryk Prezyna (concept of 2026-12-02), written up by Claude
**Date:** 2026-12-02

Depends on spec 0025 (an activity has `methods`, a list) and spec 0026
(seven activities). Replaces the "optional method" of spec 0025: a
second method is no longer an add-on that never blocks, it is a choice.

Requirements: REQ-ACTV-011 to REQ-ACTV-015.

## The concept

The author's concept (2026-12-02):

1. An activity can have more than one method.
2. The assistant and the team decide together which one to use.
3. The team may later decide to use a more comprehensive method. The
   output artifact is then transformed: what is already there is kept,
   and the new method adds to it.

Before this spec, the methods of an activity were merged into one. The
first method's exit rules decided whether the activity was done, and a
second method could only add optional fields. Nothing recorded which
method the team followed.

## The methodology file

Each method keeps `id`, `name`, `source`, `steps`, and `exit`. Two keys
are new:

- `choose`: one line on when a team picks this method. The assistant
  reads it out when it offers the choice.
- `extends`: the id of an earlier method of the same activity. This
  method is that method plus more: its steps and exit rules come after
  the ones it extends. A method without `extends` stands alone.

`optional` is no longer read. Lists that define the words a register may
use (categories, relations, kinds, guiding questions, patterns) are
shared by all methods of an activity, whichever is in use, so a register
written under one method stays valid under another.

## Which method is in use

- The first method is the default.
- The method in use is recorded in the activity's state file as
  `method: <id>`. A state file without it means the default.
- `apply` with a method (`--method` on the command line, `method` in the
  assistant's tool) switches to it and records it. `apply` without one
  keeps the recorded method.
- `check` with a method shows what the activity would report under that
  method. It writes nothing and changes nothing.
- An unknown method id is refused, and the report lists the ids.
- The exit rules in use are those of the method in use, including the
  rules of every method it extends. The activity is done when those
  rules are met.

## Changing method transforms the artifact

The register and the model are not started again. On a switch:

- Everything already in the register is kept.
- A switch to a method that extends the current one adds exit rules.
  The report says which, and lists what is missing. The team adds it,
  and the next apply writes the richer model.
- A switch to a simpler method keeps the extra data in the register and
  in the model. Only the exit rules change.
- The report of the apply that switched says "Method changed from X to
  Y" and names the rules that were added or dropped.

## The two activities that now have a choice

### Identify stakeholders

| Method | `extends` | Adds to the register | Adds exit rules |
| --- | --- | --- | --- |
| `guiding-questions`, Stakeholder list from guiding questions (default) | | | has-stakeholder |
| `classify-and-rank`, Classify and rank the stakeholders | `guiding-questions` | `relation` on each stakeholder, the order of the list, conflicts and agents in the description | each-has-relation |

The method and its sources are those of spec 0025, method B. What
changes is that a team that chose it is not done until every stakeholder
has a relation.

### Define stakeholder needs

| Method | `extends` | Adds to the register | Adds exit rules |
| --- | --- | --- | --- |
| `need-per-stakeholder`, One need or more for each stakeholder (default) | | | each-has-need |
| `five-step`, Five steps of Ulrich and Eppinger | `need-per-stakeholder` | on each need: `statement` (the raw words it came from, optional), `primary` (the primary need it belongs to), `importance` (1 to 5) | each-need-has-primary, each-need-has-importance |

Source of the second method: Ulrich and Eppinger, *Product Design and
Development*, 6th edition, pp. 75-88 (method PDD6-M09 in the Reference
Activity Repository): gather raw data from customers, interpret the raw
data in terms of customer needs, organize the needs into a hierarchy of
primary and secondary needs, establish the relative importance of the
needs, and reflect on the results and the process. Spec 0025 named this
method as the later second method of the needs activity.

The importance scale is the book's survey scale: 1, the feature is
undesirable; 2, not important; 3, nice to have; 4, highly desirable;
5, critical.

**How the needs artifact is transformed.** Under the default method a
need is one requirement usage with its stakeholder. Under `five-step`,
each primary need becomes a requirement usage of its own, and each need
under it refines it (`#refinement dependency from <need> to <primary>`),
so the Stakeholders view shows the hierarchy: stakeholders, their needs,
and the primary needs the needs group under. The importance and the raw
statement go into the need's documentation. Switching back to the
default keeps all of it.

A primary need is written as a short phrase ("Protects the vaccines").
Its element name is that phrase in UpperCamelCase
(`ProtectsTheVaccines`). Two phrases that give the same name are one
primary need. A name that collides with a stakeholder, a need, or the
system is refused.

## The assistant

- The `check` and `apply` tool of every activity take an optional
  `method`, restricted to that activity's method ids.
- An apply that only passes `method` switches the method and regenerates
  from the register already saved.
- The system message tells the assistant: when an activity has more than
  one method, name each in one line (its name and `choose` text) before
  the first apply, recommend the default unless the team wants more, and
  pass the choice as `method`. To change later, call the check tool with
  the new method to show what it adds, ask the team for the missing
  data, and apply with the method and the whole data. Do not invent the
  new data.
- When the assistant offers the next activity and that activity has more
  than one method, the offer names them.
- The state file in the prompt shows the method in use, and an open
  activity's opening message names it.

## Not in this change

- A second method for the other five activities. The mechanism is
  general; which methods to add is a methodology decision.
- Converting data automatically. A switch never invents a relation, a
  primary need, or an importance; the team supplies them.
- The customer selection matrix of Ulrich and Eppinger (p. 79), and
  latent needs marked with "!".

## Acceptance criteria

- [x] `product-development.yaml` gives the second method of each of the
      two activities `extends` and `choose`, and no method says
      `optional`.
- [x] Without a recorded method, each activity behaves as before.
- [x] `apply` with a method records it; a later `apply` without one keeps
      it; `check` with a method writes nothing.
- [x] Under `classify-and-rank`, a stakeholder without a relation keeps
      the activity open.
- [x] Under `five-step`, a need without a primary need or an importance
      keeps the activity open; with both, the needs file has the primary
      needs and the refine links, and the model checks clean.
- [x] Switching from `five-step` back to the default keeps the data and
      closes the activity again.
- [x] An unknown method is refused with the list of ids.
- [x] The tools offer `method` with the activity's ids, and an apply
      with only `method` switches without writing a new register.
- [x] The prompt carries the method rules, the offer names the methods
      of an activity that has more than one.
