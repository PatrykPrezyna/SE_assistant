# Infusion pump: dry run of eight conversations

Eight short conversations between a person and the SE assistant. Together
they take an empty project through the seven guided activities, then go
back and change the scenario. The product is the infusion pump. Only
the methods already in `methodology/product-development.yaml` are used,
and in each activity the default method.

This folder is the dry run, played on 2026-12-04 with the model
`claude-haiku-4-5`. It records what the assistant actually answered and
what it wrote. The capture for the thesis is a separate, later run of
the lines in [`script/`](script/).

The tool's activity list has grown since this run. A new project now
starts with Describe the project, and Benchmark competitive products is
an optional last activity. This capture is the seven handbook activities
only. The `architecture.sysml` files under `model-after/` still say an
external interface is in the chunk's text. The current generator keeps
that interface in `process/architecture.yaml` and does not copy it into
the doc.

## Contents

| Path | What it is |
| --- | --- |
| [`script/`](script/) | The lines the person types, one JSON list per conversation. This is the version to play for the capture. |
| [`transcripts/`](transcripts/) | The dry run, one JSON file per conversation: the user and assistant turns, with the tool notes in brackets at the end of an assistant turn. |
| [`transcripts.md`](transcripts.md) | The same transcripts to read, each with its opening message and suggestions. Built by `render.py`. |
| [`model-after/`](model-after/) | The model folder as it was after each conversation: SysML files, views, and the `process/` registers and states. |
| [`variants/`](variants/) | Lines that were tried differently from the main run (see below). |
| [`play.py`](play.py) | Plays the lines of one conversation against the configured assistant, without the browser. |
| [`render.py`](render.py) | Rebuilds `transcripts.md`. |

## The eight conversations

| # | Activity (method) | What the assistant does | View |
| --- | --- | --- | --- |
| 1 | Identify stakeholders (guiding questions) | Goes through the guiding questions; ServiceTechnician and Regulator are added | Stakeholders |
| 2 | Define the system context (context diagram) | Takes the people from the stakeholder list, leaves the Regulator off, asks about power and place | Context |
| 3 | Define operational scenarios (process flow) | Builds the lanes and five ordered steps from plain sentences | DeliverInfusion activity |
| 4 | Define stakeholder needs (one need or more per stakeholder) | Names the stakeholders still without a need; reports that NEED-3 names a component | Stakeholders, with needs |
| 5 | Define system requirements (EARS) | Asks about the needs with no requirement, records a deferred reason, reports the vague word "fast" | System requirements |
| 6 | Decompose the system (schematic and chunks) | Asks which requirements each chunk covers | Decomposition |
| 7 | Define the interfaces (interactions) | Reports the context interaction no chunk carries yet; records the incidental heat | Interconnections |
| 8 | Change the scenario after the seven activities | Adds a decision, a step, and a merge from one sentence | DeliverInfusion activity |

Each conversation is a new conversation in the chat on the same project.
The opening message comes from the project's state: after conversation 1
it offers the next activity, after conversation 7 it says the seven
activities are finished.

## Where the main run differs from `script/`

The main run is one unbroken chain: each transcript was played on the
model left by the one before, and `model-after/` holds those models.
`script/` was then corrected where a line did not work well.

- **Conversation 2, first line.** The main run played a longer line. Its
  reply answered an internal check message instead of the person. The
  shorter line in `script/` was played twice on a copy, first turn only,
  and worked both times: [`variants/02-first-turn-retries.md`](variants/02-first-turn-retries.md).
- **Conversation 4.** An earlier attempt, not saved, put two needs in one
  sentence ("to set the target temperature and to trust that it stays
  stable"). The assistant split them into NEED-1 and NEED-2 without saying
  so. The main run and `script/` state them as two sentences.
- **Conversation 7.** The main run did not say the kind of each interface,
  so most interfaces have none. `script/` states the kinds. That version
  was played on a copy of `model-after/06-decomposition/`:
  [`variants/07-interfaces-with-kinds.json`](variants/07-interfaces-with-kinds.json),
  with the register it wrote beside it. In that run the assistant also
  marked the operating room's ambient heat as incidental, which the person
  did not say.

`model-after/01-identify-stakeholders/` was not saved during the run. It
was regenerated with `python methodology/stakeholder_analysis.py apply`
from the register in `model-after/02-system-context/`; the four files are
identical to the ones there.

## What the dry run showed

The replies differ from run to run. Points to watch in the capture:

- One reply (conversation 2, main run) answered the assistant's own
  internal correction message instead of the person.
- The assistant sometimes rewords what the person said: it rephrased
  REQ-1 (corrected in turn 3 of conversation 5), and in conversation 6 it
  listed the requirements in its own words, not the recorded text.
- The note "PowerUnit covers no system requirement" is in
  `process/decomposition_state.yaml`, but the assistant did not mention it.
- The stakeholder descriptions given in conversation 1 were not written
  to `process/stakeholders.yaml`.

## Replay

To capture the views, type the lines of `script/` into the chat panel of
the explorer, on a new, empty project:

```
system-explorer <empty-folder> --port 8202
```

Start a **New conversation** for each file in `script/`. The diagram
opens after each confirmed apply. Conversation 8 does not switch the
view: open the DeliverInfusion activity before sending its line.

Without the browser, from this folder:

```
python play.py <empty-folder> script/01-identify-stakeholders.json <out>/01.json
```

Then repeat with the next file and the next transcript name on the same
folder. `play.py` uses the assistant settings in `.env` (see
[`src/assistant/README.md`](../../../src/assistant/README.md)).

To look at the dry run's model, copy a `model-after/` folder and open the
copy with `system-explorer`, so the explorer's layout edits do not change
the record.
