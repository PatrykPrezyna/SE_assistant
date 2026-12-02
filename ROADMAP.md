# Roadmap

Backlog for the lightweight MBSE toolkit in [VISION.md](VISION.md).
The first three items are the author's examples. Later items merge the
thesis-derived list with the earlier FEAT-001–025. Where two items were
the same work, they are one feature. A map from the old ids is at the
bottom.

Each feature names the thesis development problem (DP) or adoption
barrier (AB) it addresses, and the stakeholder need (REQ-STK) it traces
to. System requirement ids are the rows in [REQUIREMENTS.md](REQUIREMENTS.md).

Priority: **P1** is near-term and high leverage (the author's examples,
formal R1–R3 and R7, and parser gaps that make a view untrustworthy).
**P2** is the next capability. **P3** can wait, or waits on a thesis
decision.

## Author examples

### FEAT-001 — What changed since I last opened the project

- **Priority:** P1
- **Traces:** DP5, AB7. REQ-STK-010.
- **Requirements:** none yet for the brief itself. Git pull and commit are REQ-HOST-003.
- **Rationale:** When a user opens a project, show a short summary of model and view changes since that user's last visit, and since a chosen commit. Hosted mode already pulls and commits. This is the change-awareness briefing in ARCHITECTURE.md. It does not yet compare the model with CAD or with email.

### FEAT-002 — Compare the model with email or wiki notes

- **Priority:** P1
- **Traces:** DP4, AB7, AB8. REQ-STK-011, REQ-STK-014.
- **Requirements:** none for a connector. The assistant can quote `.txt`, `.md`, and `.csv` files that already sit in the model folder (FEATURES.md, SE assistant).
- **Rationale:** Check whether the team's notes, decisions, and promised features still match the SysML model, and flag gaps. That is the place small teams actually write, beyond files dropped into the model folder.

### FEAT-003 — Connect CAD through MCP and check the model is used

- **Priority:** P1
- **Traces:** AB6, DP5. REQ-STK-009. REQ-LINK-001.
- **Requirements:** REQ-LINK-001.
- **Rationale:** A read-only check that the SysML model is used in CAD and still matches the design data. Simulation is the later half of the old digital-thread note, not a second feature. The thesis left AB6 out of R1–R8 and still treats the link as necessary in practice. The first MCP connection may take longer than the other two examples.

## Activities a small team can adopt

### FEAT-004 — Start from a development problem

- **Priority:** P1
- **Traces:** AB2, AB3, AB5. R2. REQ-STK-002.
- **Requirements:** REQ-STK-002. No system requirement yet.
- **Rationale:** The team names a problem (DP1–DP7, and DP8–DP10 if the author adopts them). The tool names at least one starting Activity and its inputs. The thesis Ch. 4 selection matrix is still a proposal. The candidate list can already support a draft picker.

### FEAT-005 — Guided methods beyond stakeholder analysis

- **Priority:** P1
- **Traces:** AB1, AB2. R1, R3. REQ-STK-001, REQ-STK-003.
- **Requirements:** REQ-ASSIST-007. Stakeholder analysis is REQ-ASSIST-005. System requirements is REQ-SYSREQ-001 through REQ-SYSREQ-005 (spec 0013). The context diagram is REQ-CTX-001 through REQ-CTX-006 (spec 0014).
- **Rationale:** Three guided activities exist. The context diagram (spec 0014) is first and names the boundary. Stakeholder analysis records who has a stake. System requirements (spec 0013) reads the needs and writes observable shall-statements. Spec 0016 walks an empty project through those three, with the diagram updating and the next activity offered when the current one is done. The worked conversation is `docs/examples/e2e-walkthrough.md` (a greenhouse box). Still open: tradespace, risk, verification, and architecture for DP1–DP3. This replaces the earlier "further methodology steps" item.

### FEAT-006 — Views a non-SysML reader can trust

- **Priority:** P1
- **Traces:** AB8. R7. REQ-STK-007.
- **Requirements:** REQ-VIEW-009, REQ-VAL-006. Warnings that already show are REQ-VAL-002.
- **Rationale:** Generate the three default views (`context`, `decomposition`, `interconnections`) and overwrite only those ids. The CoolSpine hand-made views are the reference: context shows the context block, its members, and their connections; decomposition shows the system and up to three levels, docs on, connectors hidden; interconnections shows connections among the system's first-level parts and omits the system block. Also show how many known constructs a file skipped, so the picture cannot look more complete than the text. This merges the earlier generated-views item and the skipped-construct count. The context-diagram activity now owns `views/context.json` for a model that runs that activity (spec 0014). A general generator must leave that file in place when the activity wrote it, and must still be able to create a context view for a model that has no context register. This item is not done.

### FEAT-007 — Record decisions and rationale

- **Priority:** P1
- **Traces:** DP4, DP7, DP10. Activity X05. REQ-STK-012.
- **Requirements:** REQ-ACT-004.
- **Rationale:** Capture a design or trade-off decision and why it was taken, outside the SysML text, so a later review can use it. The activity diagram can already be edited. It has nowhere to keep the reason. This includes the earlier "decision rationale on an activity" item.

### FEAT-008 — Traceability and change impact

- **Priority:** P2
- **Traces:** DP5. Activities X07, X08. REQ-STK-015.
- **Requirements:** REQ-PARSE-004, REQ-PARSE-015, and REQ-VIEW-004 exist. No impact or baseline requirement yet.
- **Rationale:** Satisfy, verify, derive, refine, trace, and the traceability view exist. The book spellings are read (REQ-PARSE-015). Still missing: what a change affects, and a baseline.

### FEAT-009 — Progress across disciplines

- **Priority:** P2
- **Traces:** DP4, DP5, DP6. REQ-STK-013.
- **Requirements:** traces only (REQ-PARSE-004, REQ-VIEW-004). No test-status overview.
- **Rationale:** A person responsible for the product sees requirements, models, and tests connected, across disciplines. The model does not yet hold a test or progress status.

### FEAT-010 — Architecture and interfaces as a first step

- **Priority:** P2
- **Traces:** DP3. REQ-STK-001, REQ-STK-002.
- **Requirements:** none yet.
- **Rationale:** Split the product into modules and name interfaces before detailed design, including a document-first path that can move into the model later. Thesis Ch. 4 notes that interface management was not taken from the handbook, so the method needs another source.

### FEAT-011 — End-to-end medical-device example

- **Priority:** P2
- **Traces:** AB4. R4. REQ-STK-004.
- **Requirements:** REQ-PROJ-004, REQ-PROJ-005 ship two smaller examples.
- **Rationale:** The thesis evaluation still needs the start-to-finish medical-device project (SO5). The insulin pump and the Masterclass infusion pump are editable and packaged. Neither is that end-to-end example, and neither decomposes the product into mechanical, electronic, and software parts.

### FEAT-012 — Publish a running-cost estimate

- **Priority:** P2
- **Traces:** AB5, AB9. R8. REQ-STK-008.
- **Requirements:** REQ-STK-008. No system requirement for the estimate.
- **Rationale:** The toolkit is open source and needs no MBSE license. R8 also asks for an estimate of hosting and assistant cost. That estimate is not in the repo. It is the formal handle on the business-case barrier.

### FEAT-013 — Model edits fast enough for a meeting

- **Priority:** P2
- **Traces:** AB7. REQ-STK-010.
- **Requirements:** REQ-ACT-002, REQ-ACT-003, REQ-VIEW-011. Speed is unmeasured.
- **Rationale:** The thesis withdrew a formal requirement for updating a model during a meeting. Direct editing and the assistant can change the model now. Nothing shows that a small agreed change lands before the meeting moves on. Complements FEAT-001.

### FEAT-014 — Concept selection with the reason visible

- **Priority:** P2
- **Traces:** DP10. REQ-STK-012.
- **Requirements:** REQ-ACT-004, once decisions can be stored.
- **Rationale:** Support choosing a concept or architecture so one person does not pick it quickly with the reason left unstated. DP10 is author-only and not yet a Ch. 4 selection criterion.

### FEAT-015 — Publish views where the team already reads

- **Priority:** P2
- **Traces:** AB8. R6. REQ-STK-006, REQ-STK-014.
- **Requirements:** REQ-PUB-001, REQ-PUB-002. No wiki connector.
- **Rationale:** Put views in the wiki (or the tool the team already opens), so diagrams stay in that place. The static published Viewer is the current step.

### FEAT-016 — Regulatory obligations for a medical device

- **Priority:** P2 if the medical-device demonstration is in focus, otherwise P3
- **Traces:** Activity X04. No REQ-STK. Thesis Ch. 4 notes X04 answers no DP1–DP7.
- **Requirements:** none.
- **Rationale:** Guide identification of regulatory obligations for the medical-device example. It is for SO5 credibility, not for DP1–DP7 as currently applied.

### FEAT-039 — Regulated-use readiness

- **Priority:** P3
- **Traces:** Activity X04. FEAT-016. No REQ-STK.
- **Requirements:** none. Research note: [docs/research/qms-comparison.md](docs/research/qms-comparison.md).
- **Rationale:** Ideas from two open medical-device quality systems (Tidepool qmsOS and the GSTT GitHub template) for using the explorer as a design-control aid beside a real QMS. The note ranks them: link to an external QMS, export a trace table, cut a baseline pack, record a second-person review, and add a small hazard log. No application change is in this item yet.

## Model fidelity

These keep the parser and trust gaps from the first backlog. They serve R7 and DP5: a reader should not trust a picture the text does not support.

### FEAT-017 — Parse constraint and objective bodies

- **Priority:** P1
- **Traces:** DP1. REQ-STK-005, REQ-STK-007.
- **Requirements:** REQ-PARSE-012, REQ-PARSE-013. Current skip is REQ-PARSE-014. Bug: BUG-005.
- **Rationale:** The Masterclass infusion pump keeps an invariant and `assume` / `require` objectives that the diagram never shows, and `--check` stays quiet. One feature covers both the constraint text and the use-case objective.

### FEAT-018 — Standard SysML the official parser accepts

- **Priority:** P1
- **Traces:** AB1. R7. REQ-STK-007.
- **Requirements:** REQ-PARSE-011, REQ-VAL-003. Bug: BUG-004.
- **Rationale:** `ibd def` and `use case useDiagram` are gone. `actor def`, unquoted `satisfy`, and the old `perform action` block still fail a conforming parser. The difference list is NOTATION.md and FEATURES.md, Dialect notes.

### FEAT-019 — String-aware block scanner

- **Priority:** P2
- **Traces:** DP5. REQ-STK-007.
- **Requirements:** REQ-PARSE-019. Bug: BUG-002.
- **Rationale:** A quote that contains `{`, `}`, or `;` can split a block. The official parser is the grammar. The built-in scanner should not treat those characters as structure.

### FEAT-020 — Part-based perform from the book

- **Priority:** P2
- **Traces:** AB4. REQ-STK-004.
- **Requirements:** REQ-PARSE-016. Swimlane `perform` is REQ-PARSE-008. Bug: BUG-009.
- **Rationale:** Spec 0007 names a Masterclass part-owned `perform` beyond the swimlane forms. That spelling is not in this repo. The activity editor already writes `perform <step>;` inside the actor.

### FEAT-021 — Show library imports, the book view, and the start transition

- **Priority:** P3
- **Traces:** AB4, AB7. REQ-STK-004, REQ-STK-007.
- **Requirements:** REQ-PARSE-018, REQ-PARSE-014. Bugs: BUG-006, BUG-007.
- **Rationale:** `ScalarValues` / `SI` imports and the `DS_Views` view declaration disappear. The initial `transition … start then …` is not drawn because it has no source state.

### FEAT-022 — Resolve duplicate simple names on purpose

- **Priority:** P3
- **Traces:** DP5. REQ-STK-015.
- **Requirements:** REQ-PARSE-017. Bug: BUG-001.
- **Rationale:** The first definition wins, with a warning. Two elements named Controller will attach edges to the wrong one as models grow.

### FEAT-023 — EARS checks on requirement text

- **Priority:** P2
- **Traces:** DP1. R3. REQ-STK-003.
- **Requirements:** REQ-VAL-004.
- **Rationale:** This repo writes its own requirements in EARS form. The same check belongs on requirement statements in a model. Spec 0012 adds light wording notes on stakeholder needs (vague words, a possible split, a design prescription). Those notes are not an EARS check, they do not require "shall" or units, and they do not apply to system requirements. This item is still open.

### FEAT-024 — Ask the coding agent to validate views

- **Priority:** P2
- **Traces:** AB7. REQ-STK-010.
- **Requirements:** REQ-VIEW-012.
- **Rationale:** Views live beside the model. An agent that edits `.sysml` should check those views and ask whether they need an update.

### FEAT-025 — Convention linter

- **Priority:** P2
- **Traces:** AB1. R3. REQ-STK-003.
- **Requirements:** REQ-VAL-007.
- **Rationale:** ARCHITECTURE.md specifies UpperCamelCase definitions, lowerCamelCase usages, and a single usage named after its definition. Stakeholder analysis checks some names. A general model has no linter.

### FEAT-026 — CI for the suite and the model checks

- **Priority:** P2
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** REQ-VAL-005, REQ-VAL-007. Bug: BUG-012.
- **Rationale:** The unittest suite, and later the pilot parser plus the linter, never run on a pull request.

## Later, or waiting on a thesis decision

### FEAT-027 — Configuration and variants

- **Priority:** P3
- **Traces:** DP9. REQ-STK: none (DP9 has no R-ID and no REQ-STK row).
- **Requirements:** none.
- **Rationale:** Help a make-to-order team tell standard content from customer-specific content. Not yet a Ch. 4 selection criterion.

### FEAT-028 — Planning that leaves room for rework

- **Priority:** P3
- **Traces:** DP6. Activity X01. REQ-STK: none.
- **Requirements:** none.
- **Rationale:** Plans are missed because they leave no room to iterate. Further from the viewer, and part of the evidence sits in an offer phase the thesis may exclude.

### FEAT-029 — Lessons learned and reusable outputs

- **Priority:** P3
- **Traces:** DP7. Activity X10. REQ-STK: none.
- **Requirements:** none.
- **Rationale:** Results depend less on individuals when prior outputs can be reused. DP7 rests on the literature. It was not named in the interviews.

### FEAT-030 — Offer-phase support

- **Priority:** P3
- **Traces:** DP8. REQ-STK: none.
- **Requirements:** none.
- **Rationale:** Help a team show cost, scope, and promised features when a solution is sold before it is developed. Do not build this until the author decides whether the offer phase is inside the approach.

### FEAT-031 — Reject bad JSON on every write

- **Priority:** P3
- **Traces:** AB8 (the browser tool has to stay usable). REQ-STK-006.
- **Requirements:** REQ-CLI-002. Bug: BUG-003.
- **Rationale:** Layout and view writes still let a non-JSON body escape. The other write routes return 400.

### FEAT-032 — Split the viewer script

- **Priority:** P3
- **Traces:** R7. REQ-STK-007.
- **Requirements:** none. Bug: BUG-011.
- **Rationale:** `viewer.html` holds the diagram, the activity editor, and the project chrome in one script. Isolating that state keeps the Edge tests from being one point of coverage.

### FEAT-033 — Review `layout.json`

- **Priority:** P3
- **Traces:** R7. REQ-STK-007.
- **Requirements:** REQ-VIEW-002.
- **Rationale:** The file still holds documentation links, the tree panel, the active view, and expert mode. This item is the decision about whether that split should stay.

### FEAT-034 — Time the official parser against the JamieD parser

- **Priority:** P3
- **Traces:** AB2. R8. REQ-STK-008.
- **Requirements:** REQ-VAL-003.
- **Rationale:** Is the pilot parser fast enough once caches are warm, or should the extension parser stay the everyday check? Both commands exist.

### FEAT-035 — Editor extension

- **Priority:** P3
- **Traces:** AB8, AB9. REQ-STK-006.
- **Requirements:** hosted mode is REQ-HOST-001. No extension requirement yet.
- **Rationale:** Cloud hosting is shipped. An easier install, possibly a VS Code or Cursor extension, is still open. The browser remains the way a teammate opens a model with nothing else installed.

### FEAT-036 — Try other open models

- **Priority:** P3
- **Traces:** AB4. R4. REQ-STK-004.
- **Requirements:** REQ-PROJ-004, REQ-PROJ-005.
- **Rationale:** The packaged examples are the insulin pump and the Masterclass infusion pump. Cool Spine is the large reference, in its own repo. Further open models, local and hosted, are still worth running through the parser.

### FEAT-037 — Have people use it

- **Priority:** P3
- **Traces:** AB5. REQ-STK-008.
- **Requirements:** none.
- **Rationale:** The old deployment note: have people use the tool and comment. That is how a business case shows up. It is not a code change.

### FEAT-038 — Research pointers from the old README

- **Priority:** P3
- **Traces:** AB4. R3. REQ-STK-003.
- **Requirements:** none.
- **Rationale:** Still unfinished: an SE task-map link, SysML tutorials named "advent", a MAS4SysML citation, an unfinished "System modeling" entry, and similar work named "Johnsep".

## Already shipped

- **Legend.** REQ-VIEW-006.
- **Activity diagram and direct editing.** Specs 0002 and 0006. The reason for a decision is FEAT-007.
- **Dialect list.** NOTATION.md and FEATURES.md. Conformance work left is FEAT-018.
- **Unresolved-reference warning.** REQ-VAL-002. Skipped known constructs are still silent (FEAT-006, BUG-010).
- **Sidecar views and documentation links.** REQ-VIEW-002, REQ-VIEW-008.
- **Hosted browser.** REQ-HOST-001. The extension idea is FEAT-035.
- **Guided activities.** The context diagram (spec 0014, REQ-CTX) is first. Stakeholder analysis, REQ-ASSIST-005, is second. System requirements (spec 0013) is third. Further activities are FEAT-005.
- **Two packaged examples.** REQ-PROJ-004, REQ-PROJ-005. The thesis end-to-end example is FEAT-011.
- **Chat transcript and prompt save.** Spec 0015. The conversation survives a reload (REQ-ASSIST-012, REQ-ASSIST-013). Diagram edits are written without a separate Save click. Pan, zoom, and fit are kept in the browser and committed at most once per 30 seconds, with the next edit, or on leave (REQ-VIEW-014). A hosted shutdown pushes a commit that was still waiting (REQ-HOST-009).

## Former ids

The first roadmap used FEAT-001–025 for parser and engineering work. Those numbers moved:

| Was | Is |
|---|---|
| 001 Constraint bodies and 002 objectives | FEAT-017 |
| 003 Book trace forms | FEAT-008 |
| 004 Part-based perform | FEAT-020 |
| 005 Imports, book view, start transition | FEAT-021 |
| 006 String-aware scanner | FEAT-019 |
| 007 Duplicate names | FEAT-022 |
| 008 Skipped-construct count and 009 generated views | FEAT-006 |
| 010 EARS checks | FEAT-023 |
| 011 Decision rationale on an activity | FEAT-007 |
| 012 Agent validates views | FEAT-024 |
| 013 Official-parser dialect | FEAT-018 |
| 014 Further methodology steps | FEAT-005 |
| 015 CAD or simulation link | FEAT-003 |
| 016 CI | FEAT-026 |
| 017 Convention linter | FEAT-025 |
| 018 Bad JSON | FEAT-031 |
| 019 Split the viewer | FEAT-032 |
| 020 Review layout.json | FEAT-033 |
| 021 Time the parsers | FEAT-034 |
| 022 Editor extension | FEAT-035 |
| 023 Try other models | FEAT-036 |
| 024 People use it | FEAT-037 |
| 025 Research pointers | FEAT-038 |
