# Known bugs and limitations

Defects and limits that are still true on `main`. Each one names the
requirement it affects. Workarounds are what a user can do today.
Fixed notes are listed at the end so they are not re-filed.

Nothing here is a password. `COOL_SPINE_PASSWORD`, `PERITASAI_PASSWORD`,
and `PROJECT_PASSWORD_<ID>` are environment variables; the values are
never written into the repo.

## Parser gaps

### BUG-001 — Simple names collide

- **Severity:** medium
- **Description:** References resolve by the last segment of the name. Two elements with the same simple name in different packages are ambiguous: the edge attaches to whichever was registered first. A warning is emitted (REQ-PARSE-017). A fully qualified reference resolves exactly.
- **Workaround:** Use one simple name per element, or write the qualified name.
- **Requirements:** REQ-PARSE-004, REQ-PARSE-017
- **Source:** TODO.md (name resolution); FEATURES.md, Validation; `ValidationTests.test_cross_package_name_collision_warns`

### BUG-002 — The block scanner ignores quotes

- **Severity:** medium
- **Description:** `_parse_blocks` in `src/system_explorer/app.py` walks the text one character at a time. A `{`, `}`, or `;` inside a quoted string or an attribute default is treated as structure, so the tree can split in the wrong place.
- **Workaround:** Keep those characters out of quoted text, and run `python -m system_explorer.official_check` or `python -m system_explorer.jamied_check` on models that need a real grammar.
- **Requirements:** REQ-PARSE-019 (planned), REQ-VAL-003
- **Source:** TODO.md; `app.py` `_parse_blocks`. Tests: none.

### BUG-003 — Some write routes do not reject bad JSON

- **Severity:** low
- **Description:** `POST /api/projects`, `POST /api/chat`, `POST /api/model/edit`, and `POST /api/activity` answer 400 when the body is not JSON. `POST /api/layout`, `POST /api/views`, and `PUT /api/views` call `json.loads` without that handler, so a bad body becomes an unhandled exception and can write nothing useful. REQ-CLI-002 is partial.
- **Workaround:** Send a JSON object. The viewer does.
- **Requirements:** REQ-CLI-002
- **Source:** TODO.md; `app.py` `do_POST` / `do_PUT`. Tests: none.

### BUG-004 — Dialect the official parser rejects

- **Severity:** medium
- **Description:** The explorer still accepts `actor def`, an unquoted hyphenated `satisfy` reference (`satisfy REQ-201;`), and the older `perform action` swimlane block. A conforming parser rejects those. New activity edits write the standard forms (`perform` inside the actor, `first`/`then`, `fork`/`join`, `decide`/`merge`, `flow`). `ibd def` and `use case useDiagram` are no longer parsed.
- **Workaround:** Write quoted satisfy references, model actors as part definitions used with `actor` / `subject`, and keep activities in the standard spelling. See FEATURES.md, Dialect notes.
- **Requirements:** REQ-PARSE-011, REQ-PARSE-008
- **Source:** FEATURES.md, Dialect notes; ARCHITECTURE.md, Next steps

### BUG-005 — Constraint and objective bodies are not parsed

- **Severity:** medium
- **Description:** `assert constraint`, `assume constraint`, and `require constraint` are skipped, including the power invariant and the objective pre- and post-conditions in the Masterclass infusion pump. The bodies are not nodes, attributes, or edges. They do not warn, so `--check` is clean while those statements are absent from the diagram. REQ-PARSE-014 is the current contract; REQ-PARSE-012 and REQ-PARSE-013 are the intended replacement.
- **Workaround:** Read the `.sysml` file for the invariant and the objective. The curated views show the use case, the actors, and the states.
- **Requirements:** REQ-PARSE-012, REQ-PARSE-013, REQ-PARSE-014
- **Source:** specs/0007; FEATURES.md, Projects; `ValidationTests.test_known_but_unrendered_constructs_stay_silent`. `ProjectLibraryTests.test_infusion_example_is_the_masterclass_file_and_checks_clean` keeps the source lines and expects no warnings. It does not assert that the constraint text is absent from the model.

### BUG-006 — Standard-library imports and the book view declaration are dropped

- **Severity:** low
- **Description:** `public import ScalarValues::*`, `public import SI::*`, and `view 'Infusion Pump UC View' : DS_Views::SymbolicViews::gv` are skipped with no warning. Attribute types still display as written (`Real`). The explorer's views are the JSON files, not that `view` declaration.
- **Workaround:** Treat `Real` as the library real. Use the JSON views Context, Infuse medication, and Infusion behavior.
- **Requirements:** REQ-PARSE-014, REQ-PARSE-018
- **Source:** specs/0007; FEATURES.md, Projects

### BUG-007 — The initial state transition is not drawn

- **Severity:** low
- **Description:** `transition Actions::Action::start then Infusing` has no source state in the parsed machine, so it is dropped. Accept-transitions, including the Infusing self-transition, are drawn (REQ-PARSE-010).
- **Workaround:** Read the initial transition in the `.sysml` file. The behavior view shows the accept-transitions.
- **Requirements:** REQ-PARSE-010, REQ-PARSE-014
- **Source:** specs/0007; `app.py` `_read_state_machine`. No test asserts that the start edge is absent. The infusion test lists the four accept-transitions and does not mention a start edge.

### BUG-009 — Part-based perform beyond swimlanes is not supported

- **Severity:** medium
- **Description:** Swimlane `perform <step>;` inside an actor or part usage, and the older `perform activity.action;`, are read (REQ-PARSE-008). Spec 0007 names a further Masterclass "perform on parts" as unsupported. That spelling is not in this repository, so the gap is the one the spec names, not a grammar copied from the book.
- **Workaround:** Put `perform <step>;` in the actor (or part) usage that owns the lane, which is what the activity editor writes.
- **Requirements:** REQ-PARSE-016, REQ-PARSE-008
- **Source:** specs/0007. Tests: none.

### BUG-010 — Skipped constructs stay silent

- **Severity:** low
- **Description:** A statement whose first word is a known keyword the tool does not draw is omitted with no count. Unresolved references do warn, and the toolbar lists them (REQ-VAL-002). The missing piece is a per-file "N constructs skipped" note. Nested state machines are an exception: they are drawn (REQ-PARSE-010). `state def` is still silent.
- **Workaround:** Run the official or JamieD check when the diagram must be complete. Read FEATURES.md, Dialect notes, for what this parser draws.
- **Requirements:** REQ-VAL-001, REQ-VAL-006
- **Source:** TODO.md, coverage-gap note; NOTATION.md N11; FEATURES.md, Validation

## Tool limits

### BUG-011 — The viewer is one large script

- **Severity:** low
- **Description:** `src/system_explorer/viewer.html` is a single page with shared globals (about 4,300 lines). Behavior is covered by the headless Edge tests, which skip when Edge is absent.
- **Workaround:** Change one interaction at a time and run `python tests/test_system_explorer.py -v` where Edge is installed.
- **Requirements:** REQ-VIEW-003, REQ-VIEW-004, REQ-ACT-003
- **Source:** TODO.md. No `TODO` or `FIXME` comments in `src/`.

### BUG-012 — The suite does not run in CI

- **Severity:** low
- **Description:** Nothing under `.github/workflows` runs `tests/test_system_explorer.py`. The suite is manual. A model push is not gated by the pilot parser or a convention linter.
- **Workaround:** Run the suite locally before merging. Use `system-explorer <folder> --check` as a fast gate, and the official or JamieD check for grammar.
- **Requirements:** REQ-VAL-005, REQ-VAL-007
- **Source:** TODO.md; ARCHITECTURE.md, Next steps

## Fixed

Filed from the empty-project walk (spec 0016), then fixed. They are not
open bugs.

### BUG-019 — The context diagram hid the top entity under the toolbar

- **Status:** fixed
- **Description:** A new Context view stored a camera of x 24, y 24, scale 1. The top entity on the circle then sat under the toolbar and the quick-add bar, so the first diagram of a new project hid that box until the user clicked Fit. A new context view now has no camera, and the explorer fits the diagram. A camera already saved in the file is kept.
- **Requirements:** REQ-CTX-003, REQ-E2E-001
- **Source:** specs/0016

### BUG-015 — Stakeholder analysis wrote no diagram

- **Status:** fixed
- **Description:** Context apply wrote `views/context.json` and system-requirements apply wrote `views/system-requirements.json`. Stakeholder analysis wrote `stakeholders.sysml` and `user_needs.sysml` only. The needs never appeared as their own view, and a chat turn that added a stakeholder dropped the new boxes onto whichever diagram was open, including the context view.
- **Requirements:** REQ-E2E-003
- **Source:** specs/0016

### BUG-016 — An assistant edit did not refresh the activity view

- **Status:** fixed
- **Description:** After a chat turn the page reparsed the model and, when it noticed new definitions, switched view and then saved the in-memory diagram. That save could overwrite the view file the tool had just written. A later edit that added no new definition (a new connection, or a new member of a view already on screen) returned without reading the file, so the diagram stayed stale until Reload model. The page now reloads the view named by the chat reply and does not save the previous diagram over that file.
- **Requirements:** REQ-E2E-004
- **Source:** specs/0016

### BUG-017 — Finishing an activity did not offer the next one

- **Status:** fixed
- **Description:** The next activity was named only by the opening message of a new conversation. A reply in the conversation that had just applied a finished register did not have to mention it, so the walk stopped. A finished apply now adds the offer when the reply does not already name it. An apply that leaves the activity open does not.
- **Requirements:** REQ-E2E-002
- **Source:** specs/0016

### BUG-018 — A new project's chat reused another project's opening

- **Status:** fixed
- **Description:** The opening message was fetched once, for whichever project was current when the page loaded. Switching to an empty project that had no stored transcript showed that old opening, so the assistant did not start on the context diagram. A project with no stored transcript now loads its own opening from the server.
- **Requirements:** REQ-E2E-005, REQ-ASSIST-006, REQ-ASSIST-013
- **Source:** specs/0016

Filed from use, then fixed in spec 0015. They are not open bugs.

### BUG-013 — Reloading the page cleared the assistant conversation

- **Status:** fixed
- **Description:** The embedded assistant kept its transcript only in the page. A reload or a new browser session showed the opening message again, and switching project did not keep a separate conversation. The transcript is now in `localStorage`, keyed by project and, in hosted mode, by the signed-in login. The API key is not stored.
- **Requirements:** REQ-ASSIST-012, REQ-ASSIST-013
- **Source:** specs/0015

### BUG-014 — Closing the page could drop diagram edits, and a restart could drop a push

- **Status:** fixed
- **Description:** Moving an element, changing membership, display options, hidden connections, a documentation link, Edit, or the tree panel set a dirty flag and waited for Save. A reload dropped those edits. Pan and zoom on a writable project were not saved either. In hosted mode the git push waited about a second; a Render restart (SIGTERM) dropped a commit that had not been pushed, because the container disk goes away with the process. Those edits now save on their own, a pending write is flushed when the page is hidden or closed, and shutdown pushes a commit that is still waiting. Pan, zoom, and fit are kept in the browser and written with the next diagram edit, on leave, or at most once per 30 seconds, so looking around does not commit on every move.
- **Requirements:** REQ-VIEW-014, REQ-HOST-009
- **Source:** specs/0015

## Checked, and not current

These TODO.md notes are already addressed. They are not open bugs.

- Unresolved references are no longer silent. The edge is dropped and a warning is shown (REQ-PARSE-005, REQ-VAL-002).
- A legend is drawn (REQ-VIEW-006).
- `ibd def` and `use case useDiagram` are not parsed (`UseCaseParserTests.test_use_diagram_dialect_is_no_longer_parsed`).
- The activity diagram and direct editing shipped in specs 0002 and 0006.
- Hosted mode exists (REQ-HOST-001). A VS Code or Cursor extension does not; that remains FEAT-035.
- Book trace forms are parsed. `#derivation connection` with `end #original` and `end #derive` is a derive edge. `#refinement dependency` and `#trace dependency` are refine and trace edges (REQ-PARSE-015, spec 0013). BUG-008 is fixed. `#derivation dependency` was already REQ-PARSE-004.
