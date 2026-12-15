# Guided activities

Nine activities are declared in
[`methodology/product-development.yaml`](../methodology/product-development.yaml).
Eight are the core. The ninth, Benchmark competitive products, is
optional: it is listed last, it is never the current activity, and the
team starts it when they want to. The order is the suggested one. Any
activity can be started, continued, or reviewed at any time.

The first activity records what the project is about. The next seven
follow the INCOSE handbook. Each activity has one method or more, and
each method names its source. A `reference` on the activity names the
source activities, tasks, and method steps it carries out, by their ids
in the two source extractions (spec 0095). Describe the project names
no source activity: what it records is excluded by EC1.

A model folder holds one register per script under `process/`. The
script checks that register and writes standard SysML v2. The long
description of each method, exit rule, and file is in
[FEATURES.md](../FEATURES.md) under *Guided activities*.

| # | Activity | Methods | Command (add `check` or `apply` and the model folder) | Output | View |
| --- | --- | --- | --- | --- | --- |
| 1 | Describe the project | Short description | `python methodology/project_description.py` | the doc of the system part def (or `overview.json` on an older project) | Overview |
| 2 | Identify stakeholders | Guiding questions; Classify and rank | `python methodology/stakeholder_analysis.py` | `stakeholders.sysml` | Stakeholders |
| 3 | Define the system context | Context diagram | `python methodology/context_diagram.py` | `context.sysml` | Context |
| 4 | Define operational scenarios | Process flow; Operational and other life cycle concepts | `python methodology/operational_scenarios.py` | use cases in the model; `process/life_cycle_concepts.yaml` for the second method | one activity diagram per use case |
| 5 | Define stakeholder needs | One need or more per stakeholder; Five steps | `python methodology/stakeholder_analysis.py ... --activity needs` | `stakeholder_needs.sysml` | Stakeholders |
| 6 | Define system requirements | EARS; Specified and verifiable; Reviewed and agreed | `python methodology/system_requirements.py` | `system_requirements.sysml` | System requirements |
| 7 | Decompose the system | Schematic and subsystems | `python methodology/system_architecture.py` | `architecture.sysml` | Decomposition |
| 8 | Define the interfaces | Fundamental and incidental interactions | `python methodology/system_architecture.py ... --activity interfaces` | `architecture.sysml` | Interconnections |
| 9 (optional) | Benchmark competitive products | List of competing products | `python methodology/competitive_benchmarking.py` | `benchmark.sysml` | Competitive benchmark |

The first method of an activity is the default. A method with `extends`
adds its steps and exit rules to the method it names.

```
python methodology/project_description.py apply methodology/example
python methodology/stakeholder_analysis.py check methodology/example
python methodology/stakeholder_analysis.py apply methodology/example
python -m system_explorer methodology/example
```

`check` prints the method, which exit rules are still open, and notes
that do not change the result, such as guiding questions that nobody on
the stakeholder list answers. It does not write files. `apply` writes
the SysML, the activity's view, and its state under `process/`. Exit
code 0 means the activity is done, 2 means it is still open, and 1 means
the register is malformed. `methodology/example` is a small infusion
pump taken through all nine activities. Open that folder with
`system-explorer` and choose **Stakeholders**, **Context**, an activity
diagram, **System requirements**, **Decomposition**, **Interconnections**,
or **Competitive benchmark**. Drag a box to place it; the next apply
keeps that position.

A new project is `Project.sysml` and `ProjectContext.sysml` (spec 0100).
Describe the project writes the description as the doc of the system
part def in `Project.sysml`.

A need was called a user need until spec 0025. A folder that still has
`user_needs.sysml` opens, and the next apply writes
`stakeholder_needs.sysml` and removes the old file.

## Interfaces, deferred needs, and completion

Define the interfaces keeps every interface in
`process/architecture.yaml`. An interface between two subsystems or
components is a `connection` in `architecture.sysml`. An interface to
something outside the system stays in that register. It is not copied
into the part's doc, and the Interconnections view does not draw it
(BUG-031). The kind is `material`, `energy`, `signal`, or `mechanical`
(mounting, support, or a force). The kind is part of the connection's
label, for example `Mounts the motor (mechanical).`

The interfaces activity stays open while the model has no system
context, or the context has no external entities. `context: none` on
the architecture register is the escape, for a system the team says has
no outside (spec 0097). A context that does name entities is still
checked.

A deferred need is not a requirement. Apply writes
`comment DeferredNeed5 about <NeedName> /* Deferred: <reason> */`
in `system_requirements.sysml` (the digits of the need id, so `NEED-5`
becomes `DeferredNeed5`). Fields such as verification, the success
criterion, and the rationale are attributes on the requirement when the
register has them (spec 0098).
