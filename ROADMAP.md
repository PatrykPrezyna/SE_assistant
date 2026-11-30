# Roadmap

Backlog that used to live in `TODO.md`. Each item links to the planned
requirement it would satisfy. Shipped notes from that file are at the
bottom so nothing was dropped.

Priority: **P1** changes what a reader can trust in the model, **P2** is
the next product capability, **P3** is useful and can wait.

## Parser and traceability

### FEAT-001 — Parse constraint bodies

- **Priority:** P1
- **Rationale:** The Masterclass infusion pump keeps an invariant and objective text that the diagram never shows, and `--check` stays quiet. A reader can think the model is only the states and the actors.
- **Requirements:** REQ-PARSE-013, REQ-PARSE-014. Bug: BUG-005.

### FEAT-002 — Show use-case objectives (assume / require)

- **Priority:** P1
- **Rationale:** Pre- and post-conditions are how that use case states its goal. They sit in `objective { assume constraint … require constraint … }` and are skipped with the other constraint bodies.
- **Requirements:** REQ-PARSE-012, REQ-PARSE-013. Bug: BUG-005.

### FEAT-003 — Book trace forms

- **Priority:** P2
- **Rationale:** Other Masterclass files use `#refinement dependency`, `#derivation connection`, and `#trace dependency`. This tool already draws `#derivation dependency`, satisfy, verify, and stakeholder. The book spellings do not become edges.
- **Requirements:** REQ-PARSE-015. Bug: BUG-008.

### FEAT-004 — Part-based perform from the book

- **Priority:** P2
- **Rationale:** Spec 0007 names part-owned `perform` beyond the swimlane forms as unsupported. The activity editor already writes `perform <step>;` inside the actor. The book form is the remaining gap.
- **Requirements:** REQ-PARSE-016. Bug: BUG-009.

### FEAT-005 — Surface library imports, the book view, and the initial transition

- **Priority:** P3
- **Rationale:** `ScalarValues` / `SI` imports and the `DS_Views` view declaration disappear silently. The start transition `transition Actions::Action::start then Infusing` is not drawn because it has no source state.
- **Requirements:** REQ-PARSE-018, REQ-PARSE-014. Bugs: BUG-006, BUG-007.

### FEAT-006 — String-aware block scanner

- **Priority:** P2
- **Rationale:** A quote that contains `{`, `}`, or `;` can split a block. The official parser is the real grammar; the built-in scanner should at least not be fooled by strings.
- **Requirements:** REQ-PARSE-019. Bug: BUG-002.

### FEAT-007 — Resolve duplicate simple names on purpose

- **Priority:** P3
- **Rationale:** The first definition wins, with a warning. As models grow, two `Controller` elements will attach edges to the wrong one.
- **Requirements:** REQ-PARSE-017. Bug: BUG-001.

### FEAT-008 — Count skipped constructs

- **Priority:** P2
- **Rationale:** Known-but-undrawn keywords are legitimate SysML and stay silent. A per-file count tells a non-modeler that the picture is a subset.
- **Requirements:** REQ-VAL-006. Bug: BUG-010.

## Views and modeling

### FEAT-009 — Generated default views

- **Priority:** P2
- **Rationale:** Every model should get three standard views from the parse, instead of only hand-written JSON. A generator may overwrite only `context`, `decomposition`, and `interconnections`. The CoolSpine hand-made views of those ids are the reference: context (context block, members, and connections), decomposition (the system and up to three levels, docs on, connectors hidden), and interconnections (connections among the system's first-level parts, system block omitted).
- **Requirements:** REQ-VIEW-009.

### FEAT-010 — EARS checks for requirement text

- **Priority:** P2
- **Rationale:** This repo now writes its own requirements in EARS form. The same check belongs on requirement statements in a SysML model, so a need or a requirement that is not ubiquitous, event-driven, state-driven, unwanted, or optional is reported.
- **Requirements:** REQ-VAL-004.

### FEAT-011 — Decision rationale on an activity

- **Priority:** P3
- **Rationale:** The swimlane view and direct editing are in place (specs 0002 and 0006). What is still missing is a place to record why a decision went the way it did, outside the SysML text.
- **Requirements:** REQ-ACT-004.

### FEAT-012 — Ask the coding agent to validate views

- **Priority:** P2
- **Rationale:** Views and layouts live beside the model. An agent that edits `.sysml` should check those views and ask whether they need an update, instead of leaving a stale diagram.
- **Requirements:** REQ-VIEW-012.

### FEAT-013 — Finish standard SysML for the official parser

- **Priority:** P1
- **Rationale:** The difference list already exists (NOTATION.md and FEATURES.md, Dialect notes). `ibd def` and `use case useDiagram` are gone. What remains is models and spellings the pilot parser still rejects (`actor def`, unquoted satisfy, the old `perform action` block), which is the expensive direction once more files accumulate.
- **Requirements:** REQ-PARSE-011, REQ-VAL-003. Bug: BUG-004.

## Methodology and the digital thread

### FEAT-014 — Further methodology steps

- **Priority:** P2
- **Rationale:** Stakeholder analysis is the one encoded activity. The architecture still calls for requirements quality, tradespace, risk, and verification, each as a tool the assistant can run.
- **Requirements:** REQ-ASSIST-007.

### FEAT-015 — Link an element to CAD or a simulation

- **Priority:** P2
- **Rationale:** The digital-thread note in TODO.md. A CAD model or a simulation result should hang off an element the way a documentation link does, stored outside the `.sysml` files. The second digital-thread line in that file was empty and is not a separate item.
- **Requirements:** REQ-LINK-001.

## Engineering

### FEAT-016 — CI for the suite and the model checks

- **Priority:** P2
- **Rationale:** The unittest suite, and later the pilot parser plus a convention linter, never run on a pull request. Regressions depend on someone remembering the command.
- **Requirements:** REQ-VAL-005, REQ-VAL-007. Bug: BUG-012.

### FEAT-017 — Convention linter

- **Priority:** P2
- **Rationale:** ARCHITECTURE.md specifies UpperCamelCase definitions, lowerCamelCase usages, and a single usage named after its definition. Stakeholder analysis checks some of those names. There is no linter on a general model.
- **Requirements:** REQ-VAL-007.

### FEAT-018 — Reject bad JSON on every write route

- **Priority:** P3
- **Rationale:** Layout and view writes still let `json.loads` escape. The other write routes already return 400.
- **Requirements:** REQ-CLI-002. Bug: BUG-003.

### FEAT-019 — Split the viewer script

- **Priority:** P3
- **Rationale:** `viewer.html` holds the diagram, the activity editor, and the project chrome in one global script. Isolating that state makes the Edge tests less of a single point of coverage.
- **Requirements:** none. Bug: BUG-011.

### FEAT-020 — Review `layout.json`

- **Priority:** P3
- **Rationale:** TODO.md asked whether the layout file is still doing useful work. It still holds documentation links, the tree panel, the active view, and expert mode (REQ-VIEW-002). This item is the decision, not a rewrite.
- **Requirements:** REQ-VIEW-002.

### FEAT-021 — Time the official parser against the JamieD parser

- **Priority:** P3
- **Rationale:** TODO.md asked for a check on another machine: is the pilot parser fast enough once caches are warm, or should the extension parser stay the everyday backup. Both commands already exist.
- **Requirements:** REQ-VAL-003.

### FEAT-022 — Editor extension

- **Priority:** P3
- **Rationale:** Cloud hosting is shipped. TODO.md also asked for an easier install, possibly a VS Code or Cursor extension that opens the explorer on a model folder.
- **Requirements:** none yet. Hosted mode is REQ-HOST-001.

### FEAT-023 — Try other open models

- **Priority:** P3
- **Rationale:** The packaged examples are the insulin pump and the Masterclass infusion pump, and Cool Spine is the large reference. TODO.md asked to try further open models, locally and hosted.
- **Requirements:** none. Current examples are REQ-PROJ-004 and REQ-PROJ-005.

### FEAT-024 — Put the tool in front of users

- **Priority:** P3
- **Rationale:** TODO.md's deployment note: have people use it and comment. That is a product step, not a code change.
- **Requirements:** none.

### FEAT-025 — Research pointers left in the old README

- **Priority:** P3
- **Rationale:** Moved into TODO.md unfinished: an SE task-map link (TBD), SysML tutorials ("advent"), a MAS4SysML citation, an unfinished "System modeling" entry, and similar work named "Johnsep".
- **Requirements:** none.

## Already shipped (from TODO.md)

- **Legend.** REQ-VIEW-006. `ViewRenderingTests.test_legend_lists_only_visible_edge_kinds`.
- **Activity diagram, including decisions.** Specs 0002 and 0006. Rationale for a decision is still FEAT-011.
- **Concise difference list.** NOTATION.md and FEATURES.md, Dialect notes. Conformance work left is FEAT-013.
- **Unresolved-reference indicator.** REQ-VAL-002. The toolbar count replaced the request for a silent-drop warning.
- **Extra information outside the model.** Views, layout, and documentation links are sidecar JSON (REQ-VIEW-002, REQ-VIEW-008).
- **Cloud hosting.** REQ-HOST-001. The extension idea remains FEAT-022.
- **First methodology activity.** Stakeholder analysis, REQ-ASSIST-005. Later steps are FEAT-014.
