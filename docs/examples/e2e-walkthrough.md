# Walkthrough: empty project to interfaces

A short conversation that builds a model from nothing. The product is a
**greenhouse box**, not the infusion pump. It keeps seedlings at a
temperature the gardener sets.

The assistant walks eight core activities, then one optional addition:
first a short description of the project (spec 0083), then seven in the
order of the INCOSE handbook (specs 0025 and 0026), then the optional
benchmark of Ulrich and Eppinger (specs 0042 and 0059):

1. Describe the project. What the product is, who it is for, and what
   it does for them.
2. Identify stakeholders. Who has a stake in the product.
3. Define the system context. What is outside the system and interacts
   with it. The result is the context diagram.
4. Define operational scenarios. One use of the product, as an activity
   diagram.
5. Define stakeholder needs. Why each stakeholder cares.
6. Define system requirements. What the system shall do, traced back to
   a need.
7. Decompose the system. The chunks it is split into.
8. Define the interfaces. What the chunks exchange.
9. Optional: Benchmark competitive products. The products you compete
   with, and what you take from each. There are no scores for now.

The order is the suggested one. You can start, continue or review any
activity at any time: say so in the chat, or use the activity's button
under Method progress on the Overview. **Just chat** there opens the
chat for a question that is not about an activity.

You type the lines in the boxes. After each confirmed list the explorer
writes the files below and opens that diagram. You do not click Reload.

## A few SysML v2 words

The explorer stores the model as text and draws a view on top of it.

- A **package** is a named group of definitions. `package Context { ... }`
  is one file's group.
- A **part def** is a kind of thing. `part def Gardener` is the gardener
  role. `part def GreenhouseBox` is the system.
- A **part** inside another part is a usage. `part gardener : Gardener`
  means "the context has a gardener".
- A **connection** is something that crosses between two parts. Its
  `doc` comment is the line you see on the diagram, such as
  "sets the target temperature".
- A **use case** with **actions** is an activity diagram: the steps of
  one use, who performs each, and the order.
- A **requirement** is a statement with an id. A stakeholder need
  (`NEED-1`) says why someone cares. A system requirement (`REQ-1`)
  says what the system shall do.
- A **stakeholder** line on a need names who stated it.
- A **derivation connection** links a system requirement back to the
  need it came from.
- A **view** (`views/context.json` and the others) is the diagram: which
  elements are shown, and where. The explorer draws the view. It is not
  SysML text.

## Before you start

On the hosted explorer (`https://system-explorer.onrender.com`), sign in,
choose **New project**, name it Greenhouse, and open **Chat**.

Locally, from this repository, with the assistant variables set (see
`src/assistant/README.md`):

```
python -m system_explorer . --workspace --port 8202 --no-open
```

Open http://127.0.0.1:8202/ , create a project, and open Chat.

The first message should say that a new project starts with a short
description of what it is about, and ask what the product is, who it is
for, and what it does for them. If the panel says the assistant is not configured,
`ASSISTANT_BASE_URL` and `ASSISTANT_MODEL` are unset.

## 1. Describe the project

Type:

```
GreenhouseBox keeps a small home greenhouse watered and warm, so gardeners can leave their plants for a few days.
```

The assistant drafts one or two sentences from your answer and asks you
to confirm them. After you confirm, it writes the description as the
`doc` of the system part def `GreenhouseBox` in `Project.sysml`, and
records `process/description_state.yaml` with `status: done`. The
Overview shows the description under the project name.

The reply should then offer the stakeholders.

## 2. Identify stakeholders

Type:

```
The system is called GreenhouseBox. Gardener is a customer who uses it. Facilities looks after the building and never touches it. That list is complete.
```

Before you confirm, the assistant may ask a few of the guiding
questions: who buys the product, who maintains it, who approves it.
They are prompts. A question nobody answers does not keep the activity
open.

After you confirm the list, the assistant writes:

| File | What it is |
| --- | --- |
| `process/stakeholders.yaml` | The list you confirmed |
| `process/stakeholders_state.yaml` | `status: done` |
| `stakeholders.sysml` | Roles that have a stake, and the system |
| `views/stakeholders.json` | The Stakeholders view |

The Stakeholders view shows **Gardener** and **Facilities**. There are
no needs yet. Needs are the fifth activity.

The reply should then offer the system context. It should not ask for
needs.

## 3. Define the system context

Type:

```
It keeps seedlings at a set temperature. Outside it: the Gardener sets the target temperature, a WeatherStation reports the outside temperature, and a PottingBench is the place the box sits. That list is complete.
```

After you confirm the list, the assistant writes:

| File | What it is |
| --- | --- |
| `process/context.yaml` | The list you confirmed |
| `process/context_state.yaml` | `status: done` |
| `context.sysml` | The SysML context |
| `views/context.json` | The Context view |

On the diagram, **GreenhouseBox** sits in the middle. **Gardener**,
**WeatherStation**, and **PottingBench** sit around it. The lines say
what crosses the boundary, with the direction in parentheses: sets the
target temperature (in), reports the outside temperature (in), is the
place the box sits (both).

A person on the context is a stakeholder. The gardener is already a
`part def` in `stakeholders.sysml`, so `context.sysml` imports it and
does not define Gardener again. WeatherStation and PottingBench are new
part defs that specialize `ExternalSystem` and `Environment`.
Facilities has a stake and does not interact with the box, so it is not
on the context.

If you name a person here who is not on the stakeholder list, the check
says so and the assistant offers to add that person to the list. It
does not keep the context open.

The reply should then offer operational scenarios.

## 4. Define operational scenarios

Type:

```
One use is GrowSeedlings. The Gardener sets the temperature, then the GreenhouseBox holds the temperature. That is the whole use.
```

The assistant adds a use case with two steps, each in the lane of
whoever does it, and then records the activity:

| File | What it is |
| --- | --- |
| `Project.sysml` | Gains `use case def GrowSeedlings` |
| `process/scenarios_state.yaml` | `status: done` |

A use case is never written into a file that an activity generates
(`stakeholders.sysml`, `context.sysml`), because the next apply would
overwrite it. When a folder has only generated files, the use case goes
to `scenarios.sysml`.

Open the GrowSeedlings activity in the explorer: **Set Temperature** is
in the Gardener lane and **Hold Temperature** in the GreenhouseBox lane.
You can also draw or change the diagram by hand in the explorer. The
activity is done when one use has steps, every step has somebody who
does it, and every step is in order.

The reply should then offer stakeholder needs.

## 5. Define stakeholder needs

Type:

```
Gardener needs the seedlings to stay at the temperature they set. Facilities needs the box to keep working overnight without a person present. Those needs are complete.
```

After you confirm the needs, the assistant writes:

| File | What it is |
| --- | --- |
| `process/stakeholders.yaml` | The list, now with the needs |
| `process/needs_state.yaml` | `status: done` |
| `stakeholder_needs.sysml` | One requirement per need |
| `views/stakeholders.json` | The Stakeholders view, now with the needs |

The Stakeholders view shows **Gardener** and **Facilities** on the left,
and **WarmSeedlings** (`NEED-1`) and **UnattendedNight** (`NEED-2`) on
the right.

A need is a `requirement` with a `stakeholder` line. It says why. It
does not have to say "shall". This activity does not add or remove a
stakeholder. A need for someone who is not on the list is refused.

The reply should then offer system requirements.

## 6. Define system requirements

Type:

```
When the gardener sets a temperature, the GreenhouseBox shall hold the air at that temperature. That covers the gardener's need. While the box is switched on, the GreenhouseBox shall keep controlling the air. That covers the overnight need. That list is complete.
```

After you confirm the list, the assistant writes:

| File | What it is |
| --- | --- |
| `process/system_requirements.yaml` | The list you confirmed |
| `process/system_requirements_state.yaml` | `status: done` |
| `system_requirements.sysml` | The shall-statements |
| `views/system-requirements.json` | The System requirements view |

The view shows each need beside the requirement derived from it:

- `NEED-1` WarmSeedlings → `REQ-1` HoldSetTemperature
- `NEED-2` UnattendedNight → `REQ-2` KeepWorkingOvernight

Each requirement is `The GreenhouseBox shall ...`. A `#derivation
connection` records that the requirement comes from the need.

The reply should then offer the decomposition.

## 7. Decompose the system

Type:

```
Two chunks. Heater warms the air and covers REQ-1. Controller reads the temperature and switches the heater, and covers REQ-1 and REQ-2. Those chunks are complete.
```

After you confirm the chunks, the assistant writes:

| File | What it is |
| --- | --- |
| `process/architecture.yaml` | The chunks you confirmed |
| `process/decomposition_state.yaml` | `status: done` |
| `architecture.sysml` | The chunks as parts of the system |
| `views/decomposition.json` | The Decomposition view |

In `architecture.sysml` each chunk is a `part def`. `part def
GreenhouseBoxArchitecture` specializes GreenhouseBox and holds one part
per chunk. The Decomposition view shows it above **Heater** and
**Controller**.

A decomposition has at least two chunks. A requirement that no chunk
covers is a note. It does not keep the activity open.

The reply should then offer the interfaces.

## 8. Define the interfaces

Type:

```
Controller sends the switching signal to Heater. The Gardener gives the target temperature to Controller, the WeatherStation gives the outside temperature to Controller, and Heater gives warm air to the PottingBench. Those interfaces are complete.
```

After you confirm the interfaces, the assistant writes:

| File | What it is |
| --- | --- |
| `process/architecture.yaml` | The chunks, now with the interfaces |
| `process/interfaces_state.yaml` | `status: done` |
| `architecture.sysml` | Gains one connection per interface between chunks |
| `views/interconnections.json` | The Interconnections view |

The Interconnections view shows **Controller** and **Heater** with the
line "Switching signal (signal)". An interface between two chunks is a
`connection`. An interface to something outside the system (the
gardener, the weather station, the potting bench) stays in
`process/architecture.yaml`. It is not copied into the chunk's text,
and it is not drawn: the outside thing belongs to the context, not to
the system. The kind on an internal interface may be material, energy,
signal, or mechanical.

The activity is done when every chunk has an interface and every
interaction of the context is carried by a chunk. An empty context
keeps it open unless the register says `context: none`.

The reply should say the eight activities for this pass are done, name
the optional benchmark that is still open, and ask if you want to start it,
or review or change an activity. It should not start a later activity
(tradespace, risk, verification). Those are not guided yet.

## 9. Optional: Benchmark competitive products

Type:

```
We compete with a GardenFrame, an unheated cold frame for seedlings. We take from it that it is cheap and simple; the box must beat it on cold nights. That list is complete.
```

After you confirm the list, the assistant writes:

| File | What it is |
| --- | --- |
| `process/benchmark.yaml` | The products and what you take from each |
| `process/benchmark_state.yaml` | `status: done` |
| `benchmark.sysml` | One `part def` per product |
| `views/benchmark.json` | The Competitive benchmark view |

The view shows **CompetingProduct** above **GardenFrame**. The
description and what you take from it are in the product's doc. The
benchmark has no scores for now: measures of merit, to compare products
and concepts, are future work (spec 0093).

The activity is done when every product has a description and a note on
what the team takes from it.

The benchmark names no next activity: the reply asks if you want to
review or change one.

## What you should see, in one pass

| After you send | View that opens | Elements on it |
| --- | --- | --- |
| The stakeholders, confirmed | Stakeholders | Gardener, Facilities |
| The outside list, confirmed | Context | GreenhouseBox, Gardener, WeatherStation, PottingBench |
| The use, confirmed | none (open the GrowSeedlings activity) | GrowSeedlings with two steps |
| The needs, confirmed | Stakeholders | the two stakeholders, WarmSeedlings, UnattendedNight |
| The shall-statements, confirmed | System requirements | the two needs and HoldSetTemperature, KeepWorkingOvernight |
| The chunks, confirmed | Decomposition | GreenhouseBoxArchitecture, Heater, Controller |
| The interfaces, confirmed | Interconnections | Heater, Controller |
| The benchmark (optional), confirmed | Competitive benchmark | CompetingProduct, GardenFrame |

The page updates when the chat turn finishes. Reload model is still in
the menu, and you do not need it for this conversation.

## Where each activity comes from

Each activity in `methodology/product-development.yaml` names the source
activities it draws on (ids of the two extractions in the repository
systems-engineering-task-map, spec 0095), and each method names its source:

| Activity | Source activities | Source of the method |
| --- | --- | --- |
| Describe the project | none (EC1) | the tool's own steps |
| Identify stakeholders | TP02-A01 | INCOSE handbook, p. 110; Ulrich and Eppinger, p. 68 |
| Define the system context | TP02-A02, TP04-A01, TP04-A02 | the tool's own steps |
| Define operational scenarios | TP02-A02 | the tool's own steps (INCOSE handbook, p. 108) |
| Define stakeholder needs | TP02-A03, PDD6-A10 | the tool's own steps |
| Define system requirements | TP03-A02, TP02-A05, TP02-A06, TP03-A03, TP03-A04, PDD6-A11 | the tool's own steps (EARS) |
| Decompose the system | TP04-A02, TP04-A04, PDD6-A16 | Ulrich and Eppinger, pp. 193-196 |
| Define the interfaces | TP04-A04, TP05-A02, PDD6-A16 | Ulrich and Eppinger, p. 198 |
| Benchmark competitive products (optional) | PDD6-A05, PDD6-A11 | Ulrich and Eppinger, pp. 16-18 and p. 99 |
