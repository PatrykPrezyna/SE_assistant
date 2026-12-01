# Walkthrough: empty project to system requirements

A short conversation that builds a model from nothing. The product is a
**greenhouse box**, not the infusion pump. It keeps seedlings at a
temperature the gardener sets.

The assistant walks three activities, in this order:

1. Context diagram. Who and what is outside the system.
2. Stakeholder needs. Who cares, and why.
3. System requirements. What the system shall do, traced back to a need.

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

The first message should ask what the system is called, and what it is
for, in one line. That is the context diagram. If the panel says the
assistant is not configured, `ASSISTANT_BASE_URL` and `ASSISTANT_MODEL`
are unset.

## 1. Name the system

Type:

```
The system is called GreenhouseBox. It keeps seedlings at a set temperature.
```

The assistant should ask who and what is outside the box, and what
crosses the boundary. It should not write a diagram yet, and it should
not ask for needs.

Nothing new on disk yet, apart from the empty project files
(`NewProject.sysml` and `NewProjectContext.sysml`).

## 2. Context diagram

Type:

```
Outside it: a Gardener sets the target temperature, a WeatherStation reports the outside temperature, and a PottingBench is the place the box sits. That list is complete.
```

After you confirm the list, the assistant writes:

| File | What it is |
| --- | --- |
| `process/context.yaml` | The list you confirmed |
| `process/context_state.yaml` | `status: done` |
| `context.sysml` | The SysML context |
| `views/context.json` | The Context view |

On the diagram, **GreenhouseBox** sits in the middle. **Gardener**,
**WeatherStation**, and **PottingBench** sit around it. The explorer
fits the circle so the top box is not hidden under the toolbar. The
lines say what crosses the boundary, with the direction in parentheses:
sets the target temperature (in), reports the outside temperature (in),
is the place the box sits (both).

In `context.sysml` each outside thing is a `part def` that specializes
`Person`, `ExternalSystem`, or `Environment`. `part def SystemContext`
composes the system and those three, and one `connection` per line.

The reply should then offer stakeholder analysis: who has a stake, and
at least one need each. A person already on the boundary (the gardener)
can be reused. It should not offer this while the context list is still
incomplete.

## 3. Stakeholder needs

Type:

```
Stakeholders: Gardener is a customer who interacts and needs the seedlings to stay at the temperature they set. Facilities is internal, does not interact, and needs the box to keep working overnight without a person present. That list is complete.
```

After you confirm the list, the assistant writes:

| File | What it is |
| --- | --- |
| `process/stakeholders.yaml` | The list you confirmed |
| `process/state.yaml` | `status: done` for stakeholder analysis |
| `stakeholders.sysml` | Roles that have a stake |
| `user_needs.sysml` | One requirement per need |
| `views/stakeholders.json` | The Stakeholders view |

The Stakeholders view shows **Gardener** and **Facilities** on the left,
and **WarmSeedlings** (`NEED-1`) and **UnattendedNight** (`NEED-2`) on
the right. Gardener was already a part def in `context.sysml`, so this
step does not define Gardener again. Facilities is new.

A need is a `requirement` with a `stakeholder` line. It says why. It
does not have to say "shall".

The Context view is left as it was. Facilities is not added onto it.

The reply should then offer system requirements: pick a need and write
what the system shall do.

## 4. System requirements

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
connection` records that the requirement comes from the need. The
Stakeholders view does not gain the new requirements.

The reply should say the three activities are complete, and ask if you
want to review or change one. It should not start a later activity
(tradespace, risk, verification). Those are not guided yet.

## What you should see, in one pass

| After you send | View that opens | Elements on it |
| --- | --- | --- |
| The system name and purpose | none yet | — |
| The outside list, confirmed | Context | GreenhouseBox, Gardener, WeatherStation, PottingBench |
| The stakeholders and needs, confirmed | Stakeholders | Gardener, Facilities, WarmSeedlings, UnattendedNight |
| The shall-statements, confirmed | System requirements | the two needs and HoldSetTemperature, KeepWorkingOvernight |

The page updates when the chat turn finishes. Reload model is still in
the menu, and you do not need it for this conversation.
