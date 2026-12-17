# Spec 0113: The model is the only record of the system

**Status:** Implemented
**Date:** 2026-12-15. Choice 1 below was reversed by spec 0122 on
2026-12-16: the analysis and the reviews of the requirements are in the model.

Exploration: [docs/sysml-single-source-exploration.md](../docs/sysml-single-source-exploration.md),
option C.

## Problem

Everything the guided activities confirm about the system is written twice:
in a register (`process/*.yaml`) and in the `.sysml` text a script generates
from it. The register leads, so an edit of the SysML by hand is lost on the
next apply, some confirmed facts are in the register only, and the two
records already disagree in three of four folders.

## Decision

- The `.sysml` files are the only record of the system. An activity reads
  the current list from them and changes them in place.
- YAML keeps the tracking of the work only: an activity's status, the method
  in use, its exit results, and what the team still has to settle.
- Standard SysML v2 only. No statement the official parser rejects.

### Reading and writing

- `methodology/sysml_text.py` reads a file as a tree of statements with
  their positions. It keeps every statement, also those it does not
  understand. Text it cannot split into statements (an open brace, an
  unclosed comment or string) is an error that names the line.
- A change is a three-way merge. The tool writes the text for the list as it
  is in the model and for the list as it should be, and carries only the
  differences into the file. Comments, order, spelling and statements
  written by hand stay, and an unchanged list changes no byte.
- Nothing is written when the tool cannot do it safely: a declaration to be
  removed that holds statements written by hand, a declaration it has to
  change that was written in another form, or a result that does not read
  back as the list asked for. The message names the file and the line.

### Projects with registers

- A project that still has a register keeps working. The first `apply`
  converts it: what only the register has is written to the model, the
  `// Generated` header goes, and the register is deleted.
- When the two disagree, the apply writes nothing and lists the
  differences. The team says which one is right: `keep` is `register` or
  `model`. The tool does not choose.
- `check` lists the same differences and writes nothing.

### The chat tools

- The main lists (stakeholders, needs, entities, subsystems, interfaces,
  requirements, products) add and change the entries sent. An entry left out
  stays. `remove` names the entries to delete, and the report names what was
  added, changed and removed.

- `keep` (`register` or `model`) is only used after a reported conflict.

### The explorer

- The Stakeholders view, the Context view and the Edit dialog change the
  `.sysml` text in place and run the activities that read the changed files
  (`src/system_explorer/activity_files.py`). Nothing is generated over a
  person's text.
- A rename is carried to every `.sysml` file, to the parts an activity named
  after the definition, to the scenario steps and the reviews that name it,
  and to the views.
- A project with registers is converted by the first such edit. When the
  register and the model disagree, the edit is refused and nothing changes.
- The parser reads the forms below. The detail sheet shows a named `doc`
  under its name.
- A new use case never goes into a file an activity keeps its list in.

### Where each fact is

| Fact | In the model |
|---|---|
| Stakeholder: relation, interacts | `attribute relation : StakeRelation = StakeRelation::affected;`, `attribute interacts : Boolean = true;` |
| Stakeholder in no category | `part def X :> OtherStakeholder` |
| Need: importance, own words | `attribute :>> importance = 4;`, `attribute :>> statement = "...";` |
| Context: purpose | `doc Purpose /* ... */` in `SystemContext` |
| Context: direction of an interaction | `attribute direction : FlowDirection = FlowDirection::intoSystem;` on the connection |
| Context: kind of a person on the stakeholder list | `part surgeon : Surgeon, Person;` |
| Requirement: kind, metric, values, verification, rationale, steps, constraint | string attributes on the requirement; the constraint is `solutionConstraint`, because `constraint` is a keyword |
| Deferred step, deferred constraint, resolved issue | `@DeferredStep { ... }`, `@DeferredConstraint { ... }`, `@ResolvedIssue about REQ { ... }` |
| Requirements: analysis, a stakeholder's review (since spec 0122) | `doc RequirementsAnalysis`, `@StakeholderReview about Nurse { agreed = true; ... }` |
| Life cycle concepts | `life_cycle.sysml`: `doc OperationalConcept`, `doc NoConstraints`, and the metadata `@StageScenario`, `@StageNotRelevant`, `@Usability`, `@SolutionConstraint` |
| Interface: kind, incidental | `attribute kind : InterfaceKind = InterfaceKind::signal;`, `attribute incidental : Boolean = true;` on the connection |
| Component given only as words | `doc NotModeledYet1 /* Display */` in the subsystem |
| Interface to something outside | a connection in `part def PumpInContext :> SystemContext { part :>> system : PumpArchitecture; ... }` |
| No external entities | `doc NoExternalEntities` in the architecture |
| Product: lesson | `attribute :>> lesson = "...";` |

Kept in YAML, because it tracks the work: each activity's `*_state.yaml`,
and `process/system_requirements_review.yaml` with the open issues. (The
analysis and the reviews were there too until spec 0122.)

### Differences from the exploration

- The attributes of a requirement stay strings. Typed attributes, a
  `verification def` and `@Rationale` would change what the requirements
  table and the progress report read, and lose no fact by waiting.
- Deferred steps, issues, constraints and the life cycle concepts are
  metadata, not comments: each has two fields. A constraint as a requirement
  would count as a system requirement without a source.
- A stage is a string. Its name may be `transition`, a keyword the official
  parser refuses as an enum value.
- Paragraphs of a `doc` become one line, as everywhere else.

### Two choices made here

The exploration left these to the team. Either can be changed later.

1. The stakeholders' agreement to the requirements stays out of the model,
   in the review file. It is about the work, not about the system.
   **Reversed by spec 0122:** it is a result of the method, so it is in the
   model, with the analysis.
2. The life cycle concepts go into the model. This reverses spec 0076, which
   kept them in a register as a working record.

## Not in scope

- Reading a whole model written by hand that does not use the activities'
  definitions (`Stakeholder`, `StakeholderNeed`, ...). Such a file is left
  alone.
- Merging two people's edits of the same file.

## Tests

- `SysmlTextTests`: files are read and written without a changed byte; the
  merge keeps comments, order and unknown statements, or refuses.
- `ModelRecordTests`: differences, conversion, conflict and `keep`.
- `SingleSourceTests`: the gate on the example: every field reads back after
  the conversion, a second apply changes nothing, hand edits stay.
- `SingleSourceEditorTests`: the Edit dialog and the two views on the model.
- By hand: the official parser on the converted example and on copies of two
  projects.
