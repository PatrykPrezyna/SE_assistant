# Spec 0026: Three further guided activities, provisional, for testing

**Status:** Implemented (2026-12-02), with the differences listed under Implementation notes
**Author:** Patryk Prezyna (request of 2026-12-02; mapping and method steps by Claude, best judgement)
**Date:** 2026-12-02

**Superseded in part:** spec 0043 moves the repository references to rules version 6 of the Reference Activity Repository. The ids here are those of rules versions 3 and 4 (CA11 is now CA05, CA66 CA38, CA67 CA39, CA65 CA37; CA18, CA21, CA22 and CA27 are now CA12, CA15, CA16 and CA18), and PDD6-M33 is no longer attached to the operational scenarios. Its rules win where this spec says otherwise.

**Superseded in part:** spec 0031 removes item flows (`flow`, the dashed arrow, the Item flow button, `add-flow`). Its rules win where this spec says otherwise.

**Superseded in part:** spec 0092 stops copying an interface to something outside the system into the part's doc. Since then that interface stays in `process/architecture.yaml` (BUG-031). Spec 0100 adds the interface kind `mechanical`. Spec 0097 keeps Define the interfaces open on an empty context unless the register says `context: none`.

Depends on spec 0025 (four activities, methods with a source) and on
specs 0019 and 0020. Carries out part of FEAT-005 (guided methods
beyond stakeholder analysis) and FEAT-010 (architecture and interfaces).

**This list is provisional.** Its purpose is to give the assistant more
than four activities to test with. The author will go through the
selection for thesis Chapter 4 later, and that selection replaces this
list where the two differ. The mapping to the Reference Activity
Repository below is Claude's judgement and has not been reviewed.

Requirements: REQ-ACTV-006 to REQ-ACTV-009.

## Implementation notes

- **One consolidated Activity for each guided activity (5 December
  2026).** The mapping below is the one of rules version 3, in which
  activities 6 and 7 named CA22 and CA21 and three other entries under
  `also`. Rules version 4 of the Reference Activity Repository formed
  CA66 "Decompose the system into chunks" (INCOSE-074, -081, PDD6-079,
  -080) and CA67 "Define the interfaces" (INCOSE-082, -103, PDD6-082),
  and attached PDD6-M33 to CA11 as a supporting method. The methodology
  file now names CA66 and CA67, has no `also`, and lists the method
  steps under `steps`. The methods and their steps did not change. The
  two candidates named under "Two things follow" are settled by this
  for activity 7; activity 3 still carries out two of the five tasks of
  CA11.
- **Scenarios have no register.** The activity diagram editor already
  writes the use case, so `operational_scenarios.py` reads the model and
  checks it. `apply` records the state and changes no `.sysml` file. The
  assistant edits the diagram with `edit_activity` and then calls
  `scenarios_apply`. The exit rule on the order is `steps-are-ordered`.
- **A new use case is not written into a generated file.** It goes to
  the first file that no script generates, or to `scenarios.sysml`.
- **One script and one register serve activities 6 and 7**:
  `system_architecture.py` and `process/architecture.yaml`.
- **The chunks are parts of `<System>Architecture`**, a definition that
  specializes the system. The system's own part def stays where the
  stakeholder list or the context wrote it.
- **An interface to something outside the system is not a connection.**
  It is written into the chunk's text and the state. Drawing it needs a
  place where a chunk and a context entity are both parts, which the
  model does not have yet.
- **Requirement coverage is a note in both directions**, as specified.
  A chunk without an interface keeps activity 7 open. A stated reason
  for having none is not supported.

## Summary

The author named three artifacts: the activity diagram, the logical
decomposition, and the interfaces. As in spec 0025, each activity is
named by what is done, and the artifact is its output and its view.

| Order | Activity | Output artifact (view) | New? |
| --- | --- | --- | --- |
| 1 | Identify stakeholders | stakeholder list (Stakeholders) | spec 0025 |
| 2 | Define the system context | context diagram (Context) | spec 0025 |
| 3 | **Define operational scenarios** | activity diagram of a use case | this spec |
| 4 | Define stakeholder needs | stakeholder needs (Stakeholders) | spec 0025 |
| 5 | Define system requirements | system requirements (System requirements) | spec 0025 |
| 6 | **Decompose the system** | logical decomposition (Decomposition) | this spec |
| 7 | **Define the interfaces** | interfaces (Interconnections) | this spec |

The order is the handbook's, as decided for spec 0025: scenarios belong
to the same handbook activity as the context (p. 108), before the needs
(p. 109); the architecture comes after the system requirements
(pp. 120-121).

## Mapping to the Reference Activity Repository

Ids are those of `combined_activity_map.yaml` in
`systems-engineering-task-map` (rules version 3).

| Activity | What (handbook tasks) | How (textbook method) | Fit |
| --- | --- | --- | --- |
| Define operational scenarios | CA11 Develop the operational and other life cycle concepts: INCOSE-024 "Define a set of operational scenarios (or use cases)" and INCOSE-026 "Identify user interactions", p. 108 | CA25, method PDD6-M33 "Service process flow diagram", pp. 361-362 | Good for the what. The method is given by the textbook for services; here it is applied to a use of a product. |
| Decompose the system | CA18: INCOSE-074 (structural and behavioral entities of candidate architectures), p. 120. CA21 Elaborate the system architecture: INCOSE-081 (architecture models and views), p. 121 | CA22 Establish the product architecture, method PDD6-M17, steps PDD6-079 "Create a Schematic of the Product" and PDD6-080 "Cluster the Elements of the Schematic", pp. 193-196 | Good. The textbook's schematic holds functional elements and known components, which is close to a logical decomposition. Neither source uses the word "logical". |
| Define the interfaces | CA21: INCOSE-082 "Perform preliminary interface definition", p. 121. CA27: INCOSE-103 "Analyze the interfaces identified in the system architecture", p. 126. External interfaces: INCOSE-027 in CA65 | CA22, method PDD6-M17, step PDD6-082 "Identify the Fundamental and Incidental Interactions", p. 198 | Partial. The repository has no Activity for interfaces. Its notes suggest one, "Define and refine interfaces", from INCOSE-082 and INCOSE-103. Interface management (handbook section 3.2.4) was not extracted. |

Two things follow for the later, systematic pass:

- Activities 3 and 7 match tasks inside a consolidated Activity and not
  a whole one, as the context did before CA65 was formed. They are
  candidates for the same treatment.
- Activities 6 and 7 use two halves of one textbook method (PDD6-M17).
  The split is the author's; the book treats them as one.

## The three activities

Written in the form that spec 0025 gives `product-development.yaml`:
`methods` is a list, each method has a source, and each activity has a
`reference`. Step and exit texts are proposals.

```yaml
  - id: define-operational-scenarios
    name: Define operational scenarios
    order: 3
    summary: Take one use of the product and write down who does what, in which order, and what is handed over. The result is an activity diagram.
    reference:
      repository: systems-engineering-task-map
      activity: CA11
      tasks:
        - INCOSE-024
        - INCOSE-026
    inputs:
      stakeholders: stakeholders.sysml
      context: context.sysml
    methods:
      - id: process-flow
        name: Process flow of one use
        source: "Ulrich and Eppinger 2016, pp. 361-362 (PDD6-M33, given for services); INCOSE handbook 2023, p. 108"
        steps:
          - id: pick-use
            text: Name one use of the product, and the people and external systems that take part. Take them from the stakeholder list and the context.
          - id: list-steps
            text: List the steps of this use.
          - id: arrange
            text: Put the steps in order. For each step say who does it, and mark what is handed from one step to the next.
          - id: walk-through
            text: Go through the diagram with someone who knows this use, and correct it.
        exit:
          - id: has-scenario
            text: At least one use is described.
          - id: each-step-has-performer
            text: Every step has someone or something that does it.
          - id: start-to-done
            text: The steps are connected from the start to the end.
    outputs:
      model: scenarios.sysml
      view: views/<use-case>.json

  - id: decompose-the-system
    name: Decompose the system
    order: 6
    summary: Split the system into a small number of elements and say in one line what each does. The result is the logical decomposition.
    reference:
      repository: systems-engineering-task-map
      activity: CA22
      also:
        - CA18
        - CA21
      tasks:
        - INCOSE-074
        - INCOSE-081
    inputs:
      requirements: system_requirements.sysml
      context: context.sysml
    methods:
      - id: schematic-and-chunks
        name: Schematic and chunks
        source: "Ulrich and Eppinger 2016, pp. 193-196 (PDD6-M17, steps 1 and 2); INCOSE handbook 2023, pp. 120-121"
        steps:
          - id: list-elements
            text: List the elements the system needs. An element is a function the system performs or a component that is already known.
          - id: cluster
            text: Group the elements into chunks. Start with one element per chunk and merge where that helps.
          - id: describe
            text: Name each chunk and write one line on what it does.
          - id: cover-requirements
            text: Check that every system requirement is covered by at least one chunk.
        exit:
          - id: has-chunks
            text: The system has at least two chunks.
          - id: each-chunk-described
            text: Every chunk has a one-line description.
    outputs:
      model: architecture.sysml
      view: views/decomposition.json

  - id: define-the-interfaces
    name: Define the interfaces
    order: 7
    summary: For each pair of chunks that interact, and for each chunk that meets something outside the system, write down what is exchanged.
    reference:
      repository: systems-engineering-task-map
      activity: CA21
      also:
        - CA22
        - CA27
        - CA65
      tasks:
        - INCOSE-082
        - INCOSE-103
    inputs:
      architecture: architecture.sysml
      context: context.sysml
    methods:
      - id: interactions
        name: Fundamental and incidental interactions
        source: "Ulrich and Eppinger 2016, p. 198 (PDD6-M17, step 4); INCOSE handbook 2023, pp. 121 and 126"
        steps:
          - id: internal
            text: For each pair of chunks that work together, write one line on what is exchanged (material, energy, or signal).
          - id: external
            text: For each interaction in the context, name the chunk that carries it.
          - id: incidental
            text: Note interactions that are not intended, such as heat or vibration between chunks placed next to each other.
        exit:
          - id: each-chunk-connected
            text: Every chunk has at least one interface, or a stated reason for having none.
          - id: each-context-interaction-assigned
            text: Every interaction of the context ends at a chunk.
    outputs:
      model: architecture.sysml
      view: views/interconnections.json
```

## What exists in the tool today

- **Activity diagram.** The use-case activity diagram and its direct
  editing exist (specs 0002 and 0006): steps, lanes, order, decisions,
  forks, and flows. There is no register, no `check`, no `apply`, and
  the assistant does not guide it. Activity 3 adds those around the
  model text that the editor already writes.
- **Decomposition and interfaces.** The views `decomposition` and
  `interconnections` are planned as generated default views (FEAT-006),
  with the Cool Spine views as the reference. No activity writes parts
  or connections. Activities 6 and 7 are new scripts. `views/context.json`
  shows the pattern for an activity that owns its view.

## Acceptance criteria

- [x] The three activities are listed in `product-development.yaml` in
      the order above, each with a `reference` and a method `source`.
- [x] Each has `check` and `apply`. Activities 6 and 7 have a register, like the existing
      activities. A malformed register writes no SysML. A gap leaves the
      activity open and still writes the model.
- [x] Activity 3 takes its performers from the stakeholder list and the
      context. A performer who is in neither is reported.
- [x] Activity 6 writes the chunks as parts of the system. A chunk that
      covers no system requirement, and a requirement that no chunk
      covers, are notes and do not keep the activity open.
- [x] Activity 7 writes one connection per interaction between chunks, with the
      exchanged item as its text. An interaction of the context that is
      assigned to no chunk keeps the activity open.
- [x] When an activity is done, the assistant offers the next one in the
      order above.

## Out of scope

- The selection of Activities for thesis Chapter 4.
- A consolidated Activity for interfaces or for scenarios in the
  Reference Activity Repository.
- The third step of the textbook method, the rough geometric layout
  (PDD6-081).
- Trade-offs between alternative decompositions, risk, and verification
  (the rest of FEAT-005).

## Open questions for the author

1. The request said two new activities and named three artifacts. This
   spec has three. Should the decomposition and the interfaces be one
   activity, as the textbook method has them?
2. Is "Define operational scenarios" third, as in the handbook, or after
   the system requirements, so that the four activities of spec 0025
   stay together?
3. Activity names: these are plain verb forms. The repository names are
   "Establish the product architecture" (CA22) and "Elaborate the system
   architecture" (CA21). Which should the tool show?
