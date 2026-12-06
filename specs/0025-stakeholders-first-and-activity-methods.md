# Spec 0025: Stakeholders first, four activities, and more than one method per activity

**Status:** Implemented (2026-12-02), with the differences listed under Implementation notes
**Author:** Patryk Prezyna (decisions of 2026-12-01 and 2026-12-02, written up by Claude)
**Date:** 2026-12-01

**Superseded in part:** spec 0043 moves the repository references to rules version 6 of the Reference Activity Repository. The ids here are those of rules version 3 (CA10 is now CA04, CA65 CA37, CA12 CA06, CA14 CA08, CA13 CA07). Its ids win where this spec says otherwise.

Depends on spec 0019 (the methodology is a package) and spec 0020 (the
activity registry). Both move or rewrite the files this spec changes, so
do them first. Replaces the order set by spec 0014 and the single
"Stakeholder analysis" activity of spec 0012. Spec 0016 (the end-to-end
flow) follows the new order.

Requirements: REQ-ACTV-001 to REQ-ACTV-005 and REQ-ACTV-010.

## Implementation notes

- Specs 0019 and 0020 were not done first. The methodology stays in
  `methodology/`. The part of spec 0020 that this spec needs is done:
  `src/assistant/activities.py` holds one entry per activity, and the
  tools, the notes, the hand-off, the opening, and the prompt rules are
  built from it.
- The activity ids are as proposed. The tool names keep the short
  prefixes: `stakeholder_`, `context_`, `needs_`, `system_requirements_`.
- One script and one register serve activities 1 and 4. The process
  state is `process/stakeholders_state.yaml` and `process/needs_state.yaml`.
- Method B is carried by two optional fields of a stakeholder, `relation`
  and `category`, and by the order of the list. Conflicts and agents go
  into the description. It does not keep the activity open.
- All thirteen guiding questions are in the methodology file. The
  assistant is told to ask only those the list does not answer.
- The old "user need" names are read until the next apply, which writes
  the new names and removes the old files. There is no end date.
- Spec 0026 adds a third activity between the context and the needs, so
  Define stakeholder needs is fourth.

## Decisions

The author decided five things on 2026-12-01:

1. The guided flow starts with the stakeholders, as the INCOSE handbook
   does, and not with the context.
2. The overlap between the context and the stakeholders is removed.
3. Identifying the stakeholders and writing their needs are two
   activities.
4. An activity can have more than one method. Identifying stakeholders
   is the first activity with two: a list from guiding questions, and a
   classification with an order.
5. "User need" becomes "stakeholder need" everywhere.

## Summary

Three guided activities become four. Each is named by what is done, as
in the thesis (an Activity says what, a Method says how, and the output
is an artifact). "Context diagram" stays as the name of the view.

| Order | Activity | Output artifact | Reference Activity Repository |
| --- | --- | --- | --- |
| 1 | Identify stakeholders | stakeholder list | CA10 Identify stakeholders and prepare needs definition (INCOSE-019) |
| 2 | Define the system context | context diagram | CA65 Define system context and boundary (INCOSE-025, -027, -066, -071) |
| 3 | Define stakeholder needs | stakeholder needs | CA12 Elicit and define stakeholder needs (INCOSE-030 to -032) |
| 4 | Define system requirements | system requirements with derive traces | CA14 Define system requirements and product specifications |

The ids are those of `combined_activity_map.yaml` in the repository
`systems-engineering-task-map` (rules version 3). With the split, each
guided activity matches one consolidated Activity.

**The place of the context (decided 2026-12-02).** The order is the
handbook's: the stakeholders (p. 107), then the operational concept with
the context (p. 108), then the needs (p. 109). The context is therefore
the second activity, between the two stakeholder activities.

## The boundary between stakeholders and context (decision 2)

- A **stakeholder** is anyone with an interest in the product. Many
  never touch it: the payer, the regulator, the developer.
- A **context entity** is something that interacts with the system
  during its life: a person, an external system, or an environment.
- A person in the context is a stakeholder. The context activity
  therefore picks its persons from the stakeholder list and does not
  ask for them again. It asks only for external systems and
  environments, and for the interaction of each entity.
- A person named in the context who is not on the stakeholder list is
  reported, and the assistant offers to add that person to the list.
- The prompt "Who maintains or disposes of it?" moves from the context
  to the guiding questions of activity 1. The context keeps the prompts
  on power, data, or material, and on where the system is used, stored,
  or transported.

## Methods (decision 4)

`product-development.yaml` gets `methods` (a list) in place of `method`.
Each method has an id, a name, a source, and steps, which are the
attributes of a Method in the thesis (Chapter 3, structure of the
Reference Activity Repository). An activity is done when the exit rules
of at least one of its methods are met.

### Activity 1, method A: stakeholder list from guiding questions

Steps: write the list; ask the guiding questions; add anyone the list
does not cover. This is today's steps `list` and `who-is-missing`.

Source: the stakeholder classes of the INCOSE handbook, p. 110 (method
entry INCOSE-M015 in the extraction), and the stakeholder list of the
mission statement in Ulrich and Eppinger, p. 68. The six questions the
tool asks today (who uses, is affected by, pays for, regulates,
maintains, develops the product) are to be checked against the two
sources (checked in the PDFs on 2026-12-02; an earlier version of this
spec gave the list of ISO/IEC/IEEE 15288 here by mistake):

- Handbook, p. 110: stakeholders are those who "may be affected by, are
  able to influence, or will support the life cycle stages" of the
  system. Typical classes: customers, users, operators, maintainers,
  procurement, organization decision makers, approving authorities,
  regulatory bodies, developing organizations, verifiers, validators,
  support organizations, and society at large. Also the stakeholders of
  external and enabling systems, agents for those who cannot be
  contacted, and detractors.
- Textbook, p. 68: the end user, the external customer who makes the
  buying decision, and the customers inside the firm (sales force,
  service organization, production departments).

| Question today | Handbook class | Textbook |
| --- | --- | --- |
| who uses the product | users, operators | end user |
| who is affected by it | "affected by"; society at large | |
| who pays for it | customers, procurement | external customer who decides to buy |
| who regulates it | regulatory bodies, approving authorities | |
| who maintains it | maintainers, support organizations | service organization |
| who develops it | developing organizations | |
| not asked | organization decision makers; verifiers and validators; stakeholders of external and enabling systems; detractors; agents | sales force; production departments |

"Who disposes of it" (today a context prompt) is in neither list.

**Decided 2026-12-02: the guiding questions follow the two books.** Each
question names the class it comes from. The wording of the questions is
a proposal; the classes and pages are from the sources.

| # | Guiding question | Handbook, p. 110 | Textbook, p. 68 |
| --- | --- | --- | --- |
| 1 | Who uses or operates the product? | users, operators | end user |
| 2 | Who buys it, or decides to buy it? | customers, procurement | external customer who makes the buying decision |
| 3 | Who maintains or supports it? | maintainers, support organizations | service organization |
| 4 | Who develops it? | developing organizations | |
| 5 | Who produces it? | | production departments |
| 6 | Who sells it? | | sales force |
| 7 | Who verifies or validates it? | verifiers, validators | |
| 8 | Who approves or regulates it? | approving authorities, regulatory bodies | |
| 9 | Who decides about it in the organization? | organization decision makers | |
| 10 | Who owns the external systems it works with or depends on? | stakeholders of external and enabling systems | |
| 11 | Who else is affected by it? | "affected by"; society at large | |
| 12 | Who opposes it? | detractors | |
| 13 | Who speaks for a group that cannot be contacted? | agents | |

Compared with today: "who pays for it" becomes question 2, the other
five questions stay in substance, and seven are new. "Who disposes of
it" is dropped, because neither book lists it. The who-is-missing check
of the script (spec 0012) covers the same thirteen classes. A class
without a stakeholder is a note, as today, and does not keep the
activity open.

### Activity 1, method B: classify and rank the stakeholders

Steps (proposal): tag each stakeholder with its relation to the system;
put the list in order; note roles, conflicts, and agents.
Today's optional step `categorize` (customer, internal, regulatory,
other) is the start of it.

Source (decided 2026-12-02): the method follows the INCOSE handbook or
Ulrich and Eppinger, and no third source. Neither book ranks
stakeholders by weight or influence, so the method uses what the two
books do give:

- Classify by the relation to the system: affected by it, able to
  influence it, or supporting a life cycle stage (handbook, p. 110).
- Order: the end user first, then the external customer who makes the
  buying decision, then the customers inside the firm (textbook, p. 68).
  Data is gathered "from the end user of the product in all situations",
  and from other types of customers and stakeholders where they are
  clearly important (textbook, p. 79).
- Not in this method: the customer selection matrix (market segments on
  the left, types of customers across the top, the number of planned
  contacts in each cell; textbook, p. 79, Exhibit 5-5). The textbook
  places it in the first step of identifying customer needs (step
  PDD6-035 in the extraction), so it belongs to activity 3, with the
  five-step needs method. This placement follows the book and is
  Claude's reading of the decision "follow INCOSE and Ulrich".
- Note the role and perspective of each stakeholder and the conflicts
  between stakeholders (handbook, p. 107, task INCOSE-020), and name an
  agent for a stakeholder who cannot be contacted (handbook, p. 110).

Today's categories customer, internal, and regulatory are close to the
textbook's external and internal customers plus the handbook's
regulatory bodies.

### Activities 2 to 4

One method each, as today. Activity 3 keeps "at least one need for each
stakeholder; a need says why they care". The repository also holds the
five-step method of Ulrich and Eppinger for CA12 (PDD6-M09: gather raw
data, interpret it, organize the needs, set their importance, reflect).
It can become a second method of activity 3 later. It is not part of
this spec.

## Rename (decision 5)

| Today | After |
| --- | --- |
| "user need" in prompts, reports, view text, and docs | "stakeholder need" |
| `user_needs.sysml` | `stakeholder_needs.sysml` |
| `part def UserNeed`, package `UserNeeds` | `StakeholderNeed`, `StakeholderNeeds` |
| activity ids `context-diagram`, `stakeholder-analysis`, `system-requirements` | `identify-stakeholders`, `define-system-context`, `define-stakeholder-needs`, `define-system-requirements` |

A project written before the rename still opens. The tool reads the old
file and names, and writes the new ones on the next apply. How long the
old names are read is to be decided.

## Acceptance criteria

- [x] `product-development.yaml` lists the four activities in the order
      above. Each has a `reference` with the consolidated Activity id
      and the source tasks, and each method has a `source`.
- [x] Activity 1 offers method A and method B. The activity is done
      when the exit rules of method A are met. Method B is optional and
      does not block activity 2.
- [x] Activity 2 reads the stakeholder list. A person on the context is
      taken from the list. A person who is not on the list is reported
      by `check`, and `apply` still writes the model.
- [x] Activity 3 reads the stakeholder list and writes one need or more
      for each stakeholder. It does not add or remove a stakeholder.
- [x] No prompt, report, view, or document of the tool says "user need",
      apart from the notes on the rename and the closed bug reports.
      The packaged examples and `methodology/example` use the new names.
- [x] A project that has `user_needs.sysml` opens, checks clean, and is
      written with the new names on the next apply.
- [x] An empty project starts with "Identify stakeholders". When an
      activity is done, the assistant offers the next one in the order
      above (spec 0016).
- [x] The explorer still shows a view named **Context** for activity 2
      and **Stakeholders** for activities 1 and 3.

## Out of scope

- Stakeholder requirements as an activity of their own (CA13 in the
  repository). The flow still goes from a need to a system requirement.
- Using the context as an input of the system requirements (an
  interaction as a candidate interface requirement).
- The five-step needs method as a second method of activity 3.
- Which consolidated Activities are selected in thesis Chapter 4.

## Open questions for the author

1. Thirteen guiding questions are more than twice today's six. Are all
   thirteen asked, or is a short set asked first and the rest offered?
2. Is the customer selection matrix part of activity 3, as the textbook
   has it?
3. For how long does the tool read the old "user need" names?
