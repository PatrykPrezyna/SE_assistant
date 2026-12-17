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
- **Status:** Done (spec 0102, REQ-VIEW-060).
- **Traces:** DP5, AB7. REQ-STK-010.
- **Requirements:** REQ-VIEW-060. The element list is REQ-VIEW-036 and REQ-VIEW-057. Git pull and commit are REQ-HOST-003.
- **Rationale:** When a user opens a project, the Overview shows a one-sentence summary beside the change list: what was added or removed, the most important field change, and one new connection, since that person's last open in this browser or since the baseline the list is comparing with. The sentence is a fixed template, so it needs no language model. It does not follow a person to another computer, it does not compare with an arbitrary git commit, and it does not yet compare the model with CAD or with email.

### FEAT-002 — Compare the model with email or wiki notes

- **Priority:** P1
- **Traces:** DP4, AB7, AB8. REQ-STK-011, REQ-STK-014.
- **Requirements:** none for a connector. The assistant can quote `.txt`, `.md`, and `.csv` files that already sit in the model folder (FEATURES.md, SE assistant).
- **Rationale:** Check whether the team's notes, decisions, and promised features still match the SysML model, and flag gaps. That is the place small teams actually write, beyond files dropped into the model folder.

### FEAT-003 — Connect CAD through MCP and check the model is used

- **Priority:** P1
- **Traces:** AB6, DP5. REQ-STK-009. REQ-LINK-001.
- **Requirements:** REQ-LINK-001. The place a connector reports to exists (REQ-LINK-002, spec 0048): the Overview page lists the connected models and shows the last synchronization. The connector itself is this feature.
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
- **Rationale:** Eight guided activities exist: seven in the order of the INCOSE handbook (specs 0025 and 0026), identify stakeholders, define the system context, define operational scenarios, define stakeholder needs, define system requirements, decompose the system, and define the interfaces, and benchmark competitive products as an optional addition (specs 0042 and 0059). The order is suggested, not enforced: any activity can be started, continued or reviewed at any time, from the chat or from its row on the Overview, and a Just chat row opens the chat outside the activities. Each names the source activities it draws on (spec 0095) and the source of its method. The list is provisional until the selection in thesis Chapter 4 is made. An empty project is walked through all eight, with the diagram updating and the next core activity offered when the current one is done. The worked conversation is `docs/examples/e2e-walkthrough.md` (a greenhouse box). Define operational scenarios has a second method that covers the life cycle stages, usability, the constraints on the solution and the operational concept (spec 0076). Define system requirements has two more methods, specified and verifiable (spec 0077), then reviewed and agreed (spec 0078). Still open: tradespace, risk, and verification. Stakeholder requirements as an activity of their own, the five-step needs method of Ulrich and Eppinger, and the context as an input of the system requirements are open as well. This replaces the earlier "further methodology steps" item.

### FEAT-006 — Views a non-SysML reader can trust

- **Priority:** P1
- **Traces:** AB8. R7. REQ-STK-007.
- **Requirements:** REQ-VIEW-009. Done part: REQ-VAL-006 (spec 0119), REQ-VAL-002.
- **Rationale:** Generate the three default views (`context`, `decomposition`, `interconnections`) and overwrite only those ids. The CoolSpine hand-made views are the reference: context shows the context block, its members, and their connections; decomposition shows the system and up to three levels, docs on, connectors hidden; interconnections shows connections among the system's first-level parts and omits the system block. The second half of this item is done: the header shows how many statements of the model no view shows, with a list by file (spec 0119). The context-diagram activity now owns `views/context.json` for a model that runs that activity (spec 0014). A general generator must leave that file in place when the activity wrote it, and must still be able to create a context view for a model that has no context register. The generated views are not done. Standard mode now spells a CamelCase identifier as words (spec 0100, REQ-VIEW-059). An element with a quoted name that contains a space is listed as not shown, and is still not drawn (BUG-059).

### FEAT-007 — Record decisions and rationale

- **Priority:** P1
- **Traces:** DP4, DP7, DP10. Activity X05. REQ-STK-012.
- **Requirements:** REQ-ACT-004.
- **Rationale:** Capture a design or trade-off decision and why it was taken, outside the SysML text, so a later review can use it. The activity diagram can already be edited. It has nowhere to keep the reason. This includes the earlier "decision rationale on an activity" item.

### FEAT-008 — Traceability and change impact

- **Priority:** P2
- **Traces:** DP5. Activities X07, X08. REQ-STK-015.
- **Requirements:** REQ-PARSE-004, REQ-PARSE-015, REQ-VIEW-004, and REQ-VIEW-020 exist. No impact or baseline requirement yet.
- **Rationale:** Satisfy, verify, derive, refine, trace, and the traceability view exist. The Traceability View (spec 0040) lays out stakeholders, needs, requirements, elements, and verification from the model. The architecture activity records what a chunk covers only in its doc text, so no `satisfy` line reaches a chunk yet; the chunks are off the Traceability View until one does (spec 0062), and its elements column is empty for a model the activities wrote. The book spellings are read (REQ-PARSE-015). Still missing: what a change affects, and a baseline.

### FEAT-009 — Progress across disciplines

- **Priority:** P2
- **Traces:** DP4, DP5, DP6. REQ-STK-013.
- **Requirements:** traces (REQ-PARSE-004, REQ-VIEW-004) the trace gaps on the Overview page (REQ-VIEW-033, REQ-VIEW-034, spec 0048), and method progress, what changed since a baseline, and the progress report (REQ-VIEW-035 to REQ-VIEW-037, spec 0049; its link is hidden for now, spec 0103). No test-status overview.
- **Ideas noted for the Overview page**, not built: requirements that are vague or still hold a placeholder; requirement margins and budgets, once values are computed; verification results, once a test result has a place; a risk list; the people and the discipline each one owns; the linked documents in one list; deleting and renaming a baseline; a company template and diagram pictures in the progress report.
- **Rationale:** A person responsible for the product sees requirements, models, and tests connected, across disciplines. The model does not yet hold a test or progress status.

### FEAT-010 — Architecture and interfaces as a first step

- **Priority:** P2
- **Traces:** DP3. REQ-STK-001, REQ-STK-002.
- **Requirements:** REQ-ACTV-037 names a fourth interface kind, `mechanical`, and tells the assistant not to link a frame to every part it holds (spec 0100).
- **Rationale:** Split the product into modules and name interfaces before detailed design, including a document-first path that can move into the model later. Thesis Ch. 4 notes that interface management was not taken from the handbook, so the method needs another source. The document-first path is still open. The guided activity already writes interfaces (REQ-ACTV-008, REQ-ACTV-009), now including a mechanical kind.

### FEAT-011 — End-to-end medical-device example

- **Priority:** P2
- **Traces:** AB4. R4. REQ-STK-004.
- **Requirements:** None. No example ships (spec 0105).
- **Rationale:** The thesis evaluation still needs the start-to-finish medical-device project (SO6). The two smaller packaged examples were removed (spec 0105). Neither was that end-to-end example.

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
- **Rationale:** Support choosing a concept or architecture so one person does not pick it quickly with the reason left unstated. DP10 is author-only and not yet a Ch. 4 selection criterion. This includes defining measures of merit and comparing concepts against them. The competitive benchmark has no scores until then (spec 0093); once measures of merit exist, the competing products can be scored against the same measures as the concepts.

### FEAT-015 — Publish views where the team already reads

- **Priority:** P2
- **Traces:** AB8. R6. REQ-STK-006, REQ-STK-014.
- **Requirements:** none yet. No wiki connector.
- **Rationale:** Put views in the wiki (or the tool the team already opens), so diagrams stay in that place. A link to the hosted explorer opens one view (spec 0010).

### FEAT-047 — Organisational diagram with suppliers

- **Priority:** P2
- **Traces:** AB1, AB2. R1. REQ-STK-001, REQ-STK-003.
- **Requirements:** none yet.
- **Rationale:** A guided activity that leads to its own view: the organisation behind the product (the developing team, production, sales, service, the people who decide) and its suppliers, and who works with whom. The internal stakeholders and the suppliers belong there, not on the context diagram, which shows only who and what interacts with the system. Noted on 2026-12-09, when the context activity stopped asking about internal stakeholders. The method and its source are still to be chosen.

### FEAT-048 — Pick documentation inside the explorer

- **Priority:** P3
- **Traces:** AB6. REQ-STK-009.
- **Requirements:** none yet. Follows REQ-VIEW-044 (spec 0064).
- **Rationale:** The documentation-link dialog now sends the user to Google Drive, SharePoint / OneDrive or Dropbox to copy a share link. An embedded picker (Google Picker, Microsoft File Picker, Dropbox Chooser) would let them choose the file without leaving the page. Each needs an app registered with the provider and its keys on the server, local and hosted. Noted on 2026-12-09.

### FEAT-016 — Regulatory obligations for a medical device

- **Priority:** P2 if the medical-device demonstration is in focus, otherwise P3
- **Traces:** Activity X04. No REQ-STK. Thesis Ch. 4 notes X04 answers no DP1–DP7.
- **Requirements:** none.
- **Rationale:** Guide identification of regulatory obligations for the medical-device example. It is for SO6 credibility, not for DP1–DP7 as currently applied.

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
- **Status:** done on 2026-12-16 (specs 0102, 0105, 0118, 0120).
- **Requirements:** REQ-ACT-012, REQ-VAL-013, REQ-PARSE-011. Builds on REQ-ACT-002 and REQ-VAL-003. Bugs: BUG-004, BUG-062.
- **Rationale:** `ibd def` and `use case useDiagram` are gone. Spec 0102 made `actor def` and an unquoted hyphenated `satisfy` warn with the standard spelling. It also found that the old `perform action` block passes the pilot parser, so that block is no longer listed as a dialect. Spec 0105 moved the editor's decision guards and added its `Boolean` import. Spec 0118 gave a new use case the system as its subject. Spec 0120 compared every pattern the parser accepts with the pilot parser and warns on each one that it rejects. The difference list is NOTATION.md and FEATURES.md, Dialect notes.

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

### FEAT-053 — Point out a model that was broken outside the explorer

- **Priority:** P2
- **Traces:** AB1, AB7. R7. REQ-STK-007, REQ-STK-010.
- **Requirements:** none yet. Builds on REQ-VAL-001 and REQ-VAL-002.
- **Rationale:** A team may edit the `.sysml` files in a text editor while the explorer is closed. When the explorer starts again and the parser reports errors or warnings, the assistant should open with them: which file and line, what is wrong in plain words, and a suggested fix. It changes the file only after the team agrees. Today the page shows the error banner or the warning count, and the assistant hears only about warnings its own writes add, and about nonstandard spelling. Two things to settle in the spec: the assistant has no tool that corrects arbitrary model text, and a file an activity generates needs the fix in its register too, or the next run overwrites it.

### FEAT-025 — Convention linter

- **Priority:** P2
- **Traces:** AB1. R3. REQ-STK-003.
- **Status:** the name rules are done (spec 0121, 2026-12-16). CI is FEAT-026.
- **Requirements:** REQ-VAL-007.
- **Rationale:** ARCHITECTURE.md specifies UpperCamelCase definitions, lowerCamelCase usages, and a single usage named after its definition. Every name in every `.sysml` file is checked now, when the model loads, with `--check`, and after each write of the assistant. Other rules of simple style, such as fewer levels of nesting, have no requirement yet.

### FEAT-054 — Coach the team to good element names

- **Priority:** P2
- **Traces:** AB1, AB2. R3. REQ-STK-003.
- **Requirements:** none yet. Related: REQ-VAL-007.
- **Rationale:** The assistant should help the team choose a good name for every kind of element: stakeholders, needs, requirements, use cases, steps, parts, and interfaces. When a name is vague, abbreviated, misleading, or too close to another one, it says why and proposes one or two better names, and the team decides. Today the assistant is told to use UpperCamelCase plain words without abbreviations in the names it writes itself. It is not told what makes a good name for each kind of element, or to question a name the team gives. FEAT-025 checks the form of a name by rule. This item is about its meaning.

### FEAT-026 — CI for the suite and the model checks

- **Priority:** P2
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** REQ-VAL-005, REQ-VAL-007, REQ-VAL-012. Bug: BUG-012.
- **Spec:** specs/0018 (proposed) covers the suite and the packaged-model checks. The linter half stays FEAT-025.
- **Rationale:** The unittest suite, and later the pilot parser plus the linter, never run on a pull request. On 2026-12-01 `main` had a test that failed only on Windows (BUG-023, fixed). The code review recommends doing this before the items under Tool foundations. The pilot parser is too slow for every pull request, so it runs in a nightly run of the suite, on the models that the guided activities write (REQ-VAL-012). A new use case passes the pilot parser since spec 0118.

## Hosting the models

### FEAT-049 — Guided GitHub setup for someone hosting the tool

- **Priority:** P2
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** none yet. The manual steps are docs/hosting.md (spec 0095).
- **Rationale:** Standing the hosted explorer up means a token, an OAuth app, and the repository settings, copied from a document. A person doing it for the first time should be walked through that, including the permissions a project repository needs, instead of reading the hosting note and the GitHub settings screens side by side.

### FEAT-050 — Each user's projects live on their own GitHub account

- **Priority:** P2
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** none yet. Spec 0095 creates every project repository with the server's token, on one owner.
- **Rationale:** The app can be hosted by someone else. A user connects their own GitHub account by installing a GitHub App on that account, and their project repositories are created there, private to them. The host's token is not the owner of their models. FEAT-049 is the setup guide; this is the App that replaces the shared personal access token.

### FEAT-051 — A large software repository next to the model

- **Priority:** P3
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** none yet. Spec 0095 already keeps the app's files in `model/` and rebases before it pushes, so other commits in that repository are kept.
- **Rationale:** A project repository may also hold a large software tree. Two follow-ups, neither required for the layout: an optional sparse checkout of only `model/`, so the server does not clone the software; and path-filtered CI on that repository, so a model autosave does not start the software build.

### FEAT-052 — One editor at a time

- **Status:** shipped (spec 0101)
- **Priority:** P1
- **Traces:** AB8. R6. REQ-STK-006.
- **Requirements:** REQ-HOST-023, REQ-HOST-024, REQ-HOST-025.
- **Rationale:** Two people saving the same hosted project overwrote each other. One in-memory lease per project, on the single server, plus a model revision on each save, is enough. A CRDT or a database is not. The lease is not shared across instances (BUG-061).

## Tool foundations

From a code review on 2026-12-01. These do not add a method for the
team. They keep the tool installable, safe to host, and cheap to extend.
Each has a proposed spec, written before the code. Suggested order:
FEAT-026 (CI), then FEAT-039, FEAT-040, FEAT-043, FEAT-044, FEAT-041.
FEAT-042 shipped on 2026-12-01 (spec 0022).

### FEAT-039 — Ship the methodology inside the package

- **Priority:** P1
- **Traces:** AB9. R8 (a team runs the tool itself, without buying one). REQ-STK-008.
- **Requirements:** REQ-ASSIST-016. Bug: BUG-024.
- **Spec:** specs/0019 (proposed).
- **Rationale:** `methodology/` is outside `src/`, so the assistant works from a checkout and from the Docker image, and not after the `pip install` the README recommends.

### FEAT-040 — One place to register an activity

- **Priority:** P1, before the next guided activity (FEAT-005)
- **Traces:** AB1, AB2. R1, R3. REQ-STK-001, REQ-STK-003.
- **Requirements:** REQ-ASSIST-007.
- **Spec:** specs/0020 (proposed).
- **Rationale:** A new activity is edited into eight places today, and the agent reads a tool's outcome by searching its text. FEAT-005 names four more activities.

### FEAT-041 — Deployment names are configuration

- **Priority:** P2
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** REQ-HOST-013. It rewords REQ-HOST-004 and REQ-HOST-008.
- **Spec:** specs/0021 (proposed).
- **Rationale:** Spec 0095 removed the workspace-root project and the project hosted startup used to create. What remains is keeping any later deployment name out of the package.

### FEAT-043 — The chat and quick-add add elements the same way

- **Priority:** P2
- **Traces:** no thesis item of its own. Tool upkeep.
- **Requirements:** REQ-ASSIST-017. Bug: BUG-027.
- **Spec:** specs/0023 (proposed).
- **Rationale:** Two writers put a use case in different files, and only one of them rolls back a write that adds parser warnings.

### FEAT-044 — Saves that cannot be half-done or silently lost

- **Priority:** P2
- **Traces:** AB8. R6. REQ-STK-006.
- **Requirements:** REQ-HOST-011, REQ-HOST-012, REQ-VAL-008. Bugs: BUG-025, BUG-026.
- **Spec:** specs/0024 (proposed). Depends on FEAT-040.
- **Rationale:** A write can be cut short, a pull can overlap a write, a failed push is only in the server log, and the chat commits without running the parser.

### FEAT-045 — Housekeeping

- **Priority:** P3
- **Traces:** AB9. R8. REQ-STK-008.
- **Requirements:** none. No spec; none of these adds behavior.
- **Rationale:** Four small items.
  - There is no `LICENSE` at the root, and `pyproject.toml` names no license, author, or URL. FEAT-012 calls the toolkit open source. The author chose AGPL-3.0 on 2026-12-15 (`README.md`, License). Adding the file waits until the ownership of the code is clarified with MIT.
  - `app.py` holds the parser, the server, and the command line. Splitting it into three modules is a move with no behavior change, and CI (FEAT-026) should be in place first.
  - `tests/test_system_explorer.py` is one file of about 10,000 lines, and the suite takes four and a half minutes. Splitting it by area lets a change run its own part. `AGENTS.md` names the single file, so it changes with it.
  - `render-assistant.yaml` deploys the standalone chat. `ARCHITECTURE.md` says the team uses the chat inside the explorer. Either remove the blueprint or note that it is kept only for a provider check.

### FEAT-046 — Rename, document, and delete any element in Standard mode

- **Priority:** P2
- **Traces:** AB8. R7. REQ-STK-007.
- **Requirements:** REQ-VIEW-047 (rename and document, spec 0072). Delete: none yet.
- **Status:** Rename and document are done: the detail sheet's **Edit** button changes the SysML in place and reruns the method (specs 0072 and 0113). Delete is still open.
- **Rationale:** Standard mode (spec 0044) is meant for renaming elements, changing their `doc` text, and adding or removing elements. Before spec 0072 only activity steps could be renamed or deleted, and only documentation links could be edited. Stakeholders, needs, and external entities belong to an activity, so a delete has to go through its script, which reports what still names the element, as the Stakeholders-view bar does for adds (spec 0037).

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

### FEAT-032 — Split the viewer script

- **Priority:** P3
- **Traces:** R7. REQ-STK-007.
- **Requirements:** none. Bug: BUG-011.
- **Rationale:** `viewer.html` holds the diagram, the activity editor, and the project chrome in one script. Isolating that state keeps the Edge tests from being one point of coverage.

### FEAT-033 — Review `layout.json`

- **Priority:** P3
- **Traces:** R7. REQ-STK-007.
- **Requirements:** REQ-VIEW-002.
- **Rationale:** The file still holds documentation links, the tree panel, and the active view. This item is the decision about whether that split should stay.

### FEAT-034 — Time the official parser against the JamieD parser

- **Priority:** P3
- **Traces:** AB2. R8. REQ-STK-008.
- **Requirements:** REQ-VAL-003.
- **Rationale:** Is the pilot parser fast enough once caches are warm, or should the extension parser stay the everyday check? Both commands exist. On 2026-12-15 a warm pilot check took 12 to 20 seconds on the two projects in `projects/`. That is fast enough for a background check on each baseline (spec 0112) and too slow for each edit. The JamieD parser is not timed yet.

### FEAT-035 — Editor extension

- **Priority:** P3
- **Traces:** AB8, AB9. REQ-STK-006.
- **Requirements:** hosted mode is REQ-HOST-001. No extension requirement yet.
- **Rationale:** Cloud hosting is shipped. An easier install, possibly a VS Code or Cursor extension, is still open. The browser remains the way a teammate opens a model with nothing else installed.

### FEAT-036 — Try other open models

- **Priority:** P3
- **Traces:** AB4. R4. REQ-STK-004.
- **Requirements:** REQ-PROJ-004.
- **Rationale:** No example is packaged (spec 0105). Cool Spine is the large reference, in its own repo. Further open models, local and hosted, are still worth running through the parser.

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

- **Nested connections and activity completion.** Specs 0096 and 0097. A connection through nested parts is drawn between those parts (REQ-PARSE-020, BUG-053). Define the interfaces stays open when the system context is empty, and the assistant's "activity complete / next" line waits until the team says the list is complete (REQ-ACTV-036, REQ-ASSIST-029, BUG-054).
- **Legend.** REQ-VIEW-006.
- **Activity diagram and direct editing.** Specs 0002 and 0006. The reason for a decision is FEAT-007.
- **Dialect list.** NOTATION.md and FEATURES.md. The conformance work is FEAT-018 (done, specs 0118 and 0120).
- **Dialect warnings.** Spec 0102. `actor def` and `satisfy REQ-201;` are still drawn, and each one warns with the file, the line, and the standard spelling, in `--check`, on the page, and after an assistant write (REQ-PARSE-011, BUG-004). An edit to an older `perform action` block keeps a subject once and leaves other older blocks alone (REQ-ACT-009).
- **Unresolved-reference warning.** REQ-VAL-002. Skipped constructs are counted and listed (REQ-VAL-006, spec 0119).
- **Sidecar views and documentation links.** REQ-VIEW-002, REQ-VIEW-008.
- **Hosted browser.** REQ-HOST-001. The extension idea is FEAT-035.
- **Guest sign-in.** Spec 0054, REQ-HOST-014. Anyone with the URL signs in with a name, and their saves are committed under that name with no GitHub account. `GUEST_SIGN_IN=0` keeps it collaborators only.
- **Guided activities.** Eight, from the stakeholder list to the interfaces (specs 0025, 0026 and 0042, REQ-ACTV). Further activities are FEAT-005. Adapting the development process to the project (source activity PDD6-A06) is future work; planning the project is excluded (EC2). A guided activity names its source activities directly (spec 0095).
- **Chat transcript and prompt save.** Spec 0015. The conversation survives a reload (REQ-ASSIST-012, REQ-ASSIST-013). Diagram edits are written without a separate Save click. Pan, zoom, and fit are kept in the browser and committed at most once per 30 seconds, with the next edit, or on leave (REQ-VIEW-014). A hosted shutdown pushes a commit that was still waiting (REQ-HOST-009).

- **Request hardening.** Spec 0017. A password lock follows the file, so a locked project cannot be read from another project (REQ-HOST-010, REQ-ASSIST-015). The local server refuses another host name and a write from another site (REQ-CLI-003), and the documentation route is not a file reader (REQ-CLI-004). A chat reply cannot add an attribute to the page (REQ-ASSIST-014). Every write route rejects a bad or oversize body before writing; this was FEAT-031 and BUG-003 (REQ-CLI-002).

- **One project at a time.** Spec 0022, which replaces the sign-in rule of spec 0004; this was FEAT-042. The tool creates no project on its own, a browser has one project open, and with none open the page shows the project list (REQ-PROJ-001, REQ-PROJ-008). The assistant is told which project is open and works on that one only, its suggestions are built from that project's state, and a chat turn for another project is refused (REQ-ASSIST-018, REQ-ASSIST-019). Still open: a diagram save from a second tab that shows another project (BUG-028).

- **Choosing and changing a method.** Spec 0027. The method in use is recorded per activity, its exit rules decide whether the activity is done, and a more comprehensive method extends a simpler one, so a switch keeps the artifact and adds to it. Identify stakeholders offers classify-and-rank, and Define stakeholder needs offers the five-step method of Ulrich and Eppinger, which writes primary needs and their refine links (REQ-ACTV-011 to REQ-ACTV-015). Other activities have one method each; adding a second is a methodology decision.
- **A live run of the seven activities.** Spec 0029, with `docs/examples/vaccine-carrier-test-example.md`. Seven defects found and fixed, including claims of writes that did not happen (REQ-ASSIST-021) and a scenario without a view (REQ-ACTV-016).
- **Views in activity order.** Spec 0030. The view list and the API listing follow the order the guided activities make their views, then the team's own views in creation order, instead of the alphabet (REQ-VIEW-015).
- **Editing the Stakeholders view.** Spec 0037. The Stakeholders view adds a stakeholder or a need, connects a need to another stakeholder, and deletes a connection, in the model text (REQ-ACTV-017, REQ-ACTV-018). Deleting stakeholders or needs from the diagram is not offered yet.
- **Standard and Expert mode.** Spec 0044. The page opens in Standard mode, which edits (drag, the edit bars, the right-click menu, Chat, Undo/Redo); the Expert button adds the tree, Display, More, Save, Revert, and new view (REQ-VIEW-003, REQ-VIEW-025). Renaming, documenting, and deleting any element is FEAT-046.
- **Interface polish.** Spec 0046. One look for the controls with hover and focus states, a zoom readout and zoom limits, keys for zoom, fit and delete with a key list, toasts in place of status flashes, the page's own confirm dialog instead of the browser's, an Open Chat button on an empty project, and the detail sheet as a card in a wide window (REQ-VIEW-027 to REQ-VIEW-031).
- **Standard mode on every open.** Spec 0047. The page always opens in Standard mode; Expert is a choice for the open page and is no longer saved in `layout.json` (REQ-VIEW-032).
- **Project overview.** Spec 0048. A project opens on an Overview page: the views, the product picture and description, trace counts from the model, the connected models with what a connector last reported, and what needs attention (REQ-VIEW-033, REQ-VIEW-034, REQ-LINK-002). The CAD connector is still FEAT-003.
- **Progress on the overview.** Spec 0049. Method progress, what changed since the last visit or a baseline, the history of each connected model's synchronizations, and a progress report as a PowerPoint file (REQ-VIEW-035, REQ-VIEW-036, REQ-VIEW-037, REQ-LINK-003).
- **Views panel and header order.** Spec 0050. A panel on the left holds Overview and the views on every page and replaces the header view dropdown; Chat and Expert are alone on the right of the header (REQ-VIEW-038, REQ-VIEW-039).
- **Drop a picture on the overview.** Spec 0051. A picture dragged onto the product card is kept under `pictures/` in the project and becomes the project's picture (REQ-VIEW-040).
- **Chat open by default.** Spec 0052. The chat panel is open when the page opens (wider than a phone), and **Fit** fits the diagram to the canvas beside it (REQ-VIEW-041).
- **Examples in the Projects menu.** Spec 0053. The **Example** button is gone; the **Projects** menu lists the examples under their own heading and is placed inside the window each time it opens (REQ-PROJ-009).
- **What changed, in context and in full.** Spec 0070. Each row of the Overview's "What changed" list says where the element sits or which links it gained and lost, and "and N more" opens the whole list (REQ-VIEW-036).
- **What changed since I last opened the project.** Spec 0102. One sentence above that list, from the same diff, since this person's last open in this browser or since the baseline on screen (REQ-VIEW-060). This was FEAT-001. A view-only reader still sees it; the edit lease is spec 0101.
- **Less on the screen.** Spec 0103. The header warns only when a save failed, Help replaces Copy link and the key list, the chat says which guided activity it is in, and the Overview has no facts line, tiles or button to the last view. The progress report link is hidden for now (REQ-VIEW-061, REQ-VIEW-062, REQ-ASSIST-030).
- **A shorter Overview, opening message and use-case bar.** Spec 0106. The chat opens an unfinished activity with the first open point and the count, finished activities fold into one line, what needs attention moves up, connected models show once there is one, and the use-case bar is three buttons (REQ-VIEW-063, REQ-VIEW-064).
- **No published page.** Spec 0107. `--publish` and its static site are gone; the hosted explorer is how the team reads the model in a browser (REQ-HOST-001, REQ-PUB-001 and REQ-PUB-002 withdrawn).
- **A hidden usage loses nothing.** Spec 0108. A single part usage is hidden only when it repeats its part def, and the legend reads "has type" for typing (REQ-VIEW-065, NOTATION.md N4, N6, N14).
- **Semantic versions.** Spec 0109. Releases are numbered by semantic versioning and listed in `CHANGELOG.md`, and `--version` prints the number (REQ-CLI-005).
- **Interacts in words.** Spec 0110. A stakeholder on the diagram reads "interacts: yes" or "interacts: no" in Standard mode (REQ-VIEW-066).
- **Use cases and who takes part.** Spec 0111. Define operational scenarios starts with the list of uses and a Use cases view, and notes who is connected and does nothing and who is in no use case. A new lane is chosen from the people in the model (REQ-ACTV-038, REQ-ACTV-039, REQ-ACT-011, REQ-ASSIST-031).
- **The model keeps what the team agreed.** Specs 0098 and 0099. A deferred need's reason is a comment in the SysML and the requirements table shows it (REQ-SYSREQ-006, REQ-VIEW-056). Verification, the success criterion, the rationale and the other specification fields are attributes on the requirement (REQ-SYSREQ-007). What changed matches an element with a short id by that id and names the fields that moved (REQ-VIEW-057). A requirement still traces to one need.
- **What two methods produce is in the model and on a view.** Spec 0122. The Life cycle view shows the operational concept, the stages, what each person must know and the constraints. The analysis and the stakeholders' reviews of the requirements are in the model, and the System requirements view shows them below its table (REQ-VIEW-067, REQ-VIEW-068, REQ-ACTV-044, REQ-SSOT-009).
- **The chat and the diagrams keep to the record.** Spec 0123. An edit of a scenario records the status of its activity, the same edit twice changes nothing, the assistant renames and reverses in place and calls an activity done only when it is recorded as done (REQ-ACT-013 to REQ-ACT-015, REQ-ASSIST-032 to REQ-ASSIST-037, REQ-ACTV-045, REQ-VIEW-069 to REQ-VIEW-071, REQ-HOST-026).
- **No relationships in the doc text.** Spec 0071. A generated stakeholder or need description no longer repeats the category, the stakeholder, or the primary need that the model holds as relationships (REQ-ASSIST-026).
- **Exploratory test fixes.** Spec 0041. Activity deletes keep the lane and a new lane defines its person once (REQ-ACT-006); the bars and the warnings banner stay clear of the tree (REQ-VIEW-021); dialogs keep what was typed and show why a value is refused (REQ-VIEW-022); views open in sight and new elements land on screen (REQ-VIEW-023, REQ-CTX-009); the detail sheet follows the stakeholder-to-requirement thread (REQ-VIEW-024). Still open from that test: the example no longer matches its tests (BUG-041), a regenerated view is saved over by the explorer's copy (BUG-042), the tree crowds a phone with Edit on, a context name is made an identifier without saying so, and Delete view removes a view a method owns.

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
