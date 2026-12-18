# Known bugs and limitations

Defects and limits that are still true on `main`. Each one names the
requirement it affects. Workarounds are what a user can do today.
Fixed notes are listed at the end so they are not re-filed.

Nothing here is a password. `PROJECT_PASSWORD_<ID>` is an environment
variable; the value is never written into the repo.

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

### BUG-005 — Constraint and objective bodies are not parsed

- **Severity:** medium
- **Description:** `assert constraint`, `assume constraint`, and `require constraint` are skipped, including the power invariant and the objective pre- and post-conditions in the Masterclass infusion pump. The bodies are not nodes, attributes, or edges. They do not warn, so `--check` passes while those statements are absent from the diagram. The page and `--check` list them as not shown (spec 0119). REQ-PARSE-014 is the current contract; REQ-PARSE-012 and REQ-PARSE-013 are the intended replacement.
- **Workaround:** Read the `.sysml` file for the invariant and the objective. The curated views show the use case, the actors, and the states.
- **Requirements:** REQ-PARSE-012, REQ-PARSE-013, REQ-PARSE-014
- **Source:** specs/0007; FEATURES.md, Projects; `ValidationTests.test_known_but_unrendered_constructs_stay_silent`. `ProjectLibraryTests.test_state_machine_and_untyped_use_case_parse_without_warnings` expects no warnings. It does not assert that the constraint text is absent from the model.

### BUG-006 — Standard-library imports and the book view declaration are dropped

- **Severity:** low
- **Description:** `public import ScalarValues::*`, `public import SI::*`, and `view 'Infusion Pump UC View' : DS_Views::SymbolicViews::gv` are skipped with no warning. The `view` declaration is in the list of statements that are not shown; an import is not (spec 0119). Attribute types still display as written (`Real`). The explorer's views are the JSON files, not that `view` declaration.
- **Workaround:** Treat `Real` as the library real. Use the JSON views Context, Infuse medication, and Infusion behavior.
- **Requirements:** REQ-PARSE-014, REQ-PARSE-018
- **Source:** specs/0007; FEATURES.md, Projects

### BUG-007 — The initial state transition is not drawn

- **Severity:** low
- **Description:** `transition Actions::Action::start then Infusing` has no source state in the parsed machine, so it is not drawn. It is in the list of statements that are not shown (spec 0119). Accept-transitions, including the Infusing self-transition, are drawn (REQ-PARSE-010).
- **Workaround:** Read the initial transition in the `.sysml` file. The behavior view shows the accept-transitions.
- **Requirements:** REQ-PARSE-010, REQ-PARSE-014
- **Source:** specs/0007; `app.py` `_read_state_machine`. No test asserts that the start edge is absent. The infusion test lists the four accept-transitions and does not mention a start edge.

### BUG-009 — Part-based perform beyond swimlanes is not supported

- **Severity:** medium
- **Description:** Swimlane `perform <step>;` inside an actor or part usage, and the older `perform activity.action;`, are read (REQ-PARSE-008). Spec 0007 names a further Masterclass "perform on parts" as unsupported. That spelling is not in this repository, so the gap is the one the spec names, not a grammar copied from the book.
- **Workaround:** Put `perform <step>;` in the actor (or part) usage that owns the lane, which is what the activity editor writes.
- **Requirements:** REQ-PARSE-016, REQ-PARSE-008
- **Source:** specs/0007. Tests: none.

### BUG-059 — An element with a quoted name that contains a space is not drawn

- **Severity:** medium
- **Description:** `part def` and `requirement def` (and a usage) take the name as a word of letters and digits after an optional short id. `part def 'Hub motor';` and `requirement <'REQ-1'> 'Motor cuts off at 25 km/h' { }` match neither pattern, so the element is not a node. **It is still not drawn.** What changed (specs 0119 and 0121): it no longer disappears without a message. The page counts it and lists it as not shown, with its file and line, and the name check warns and suggests a name without spaces. The editor no longer writes such a name for a use case or a person. Standard mode spells a CamelCase identifier as words (spec 0100); the file keeps the identifier.
- **Workaround:** Keep the name UpperCamelCase (`HubMotor`, `MotorCutOffAt25KmH`) and put the sentence in the `doc`.
- **Requirements:** REQ-PARSE-001, REQ-VIEW-059, REQ-VAL-006, REQ-VAL-007
- **Source:** spec 0100. `SkippedStatementTests.test_a_quoted_name_with_a_space_is_reported` covers the report, not a drawing.

## Tool limits

### BUG-082 — An edit of a use case empties its sub-activities

- **Severity:** high
- **Description:** A step can be made a sub-activity and given steps of its own. The next edit of the use case around it, for example adding a step there, writes that sub-activity back as `first start then done;`. Its steps and lanes are lost from the file, with no message. An edit inside the sub-activity itself keeps them. Found on 2026-12-16 while working on spec 0118; the code before that work does the same.
- **Workaround:** Finish the steps of the use case before you fill a sub-activity. **Undo** right after the edit brings the steps back.
- **Requirements:** REQ-ACT-002
- **Source:** `activity_edit.py`, `_render_behavior`. Tests: none.

### BUG-011 — The viewer is one large script

- **Severity:** low
- **Description:** `src/system_explorer/viewer.html` is a single page with shared globals (about 4,300 lines). Behavior is covered by the headless Edge tests, which skip when Edge is absent.
- **Workaround:** Change one interaction at a time and run `python tests/test_system_explorer.py -v` where Edge is installed.
- **Requirements:** REQ-VIEW-003, REQ-VIEW-004, REQ-ACT-003
- **Source:** TODO.md. No `TODO` or `FIXME` comments in `src/`.

### BUG-012 — The suite does not run in CI

- **Severity:** low
- **Description:** Nothing under `.github/workflows` runs `tests/test_system_explorer.py`. The suite is manual. A model push is not gated by the pilot parser or a convention linter. A baseline or a saved version runs the pilot parser and shows the result, but blocks nothing (spec 0112).
- **Workaround:** Run the suite locally before merging. Use `system-explorer <folder> --check` as a fast gate, and the official or JamieD check for grammar.
- **Requirements:** REQ-VAL-005, REQ-VAL-007
- **Source:** TODO.md; ARCHITECTURE.md, Next steps. Proposed fix: specs/0018.

### BUG-024 — The assistant does not work after `pip install` from git

- **Severity:** medium
- **Description:** `methodology/` is outside `src/`, so it is not in the installed package. `assistant.config.repo_root` looks above the package, in `/app`, and in the current directory. Outside a checkout and outside the Docker image it finds nothing. The chat panel then reports "Methodology file not found", and the activity tools cannot be imported. The README recommends that install. `assistant.server.seed_model_folder` has the same gap and silently seeds nothing. `render.yaml` does not list `methodology/**` in its build filter, so a change there does not redeploy.
- **Workaround:** Use an editable install (`pip install -e .`) from a checkout, or the Docker image.
- **Requirements:** REQ-ASSIST-001, REQ-ASSIST-016 (planned)
- **Source:** code review, 2026-12-01. Tests: none. Proposed fix: specs/0019.

### BUG-025 — A failed hosted push is only written to the server log

- **Severity:** medium
- **Description:** A hosted save commits in the container and pushes about a second later. When that push fails twice, `GitSync._push_background` prints a warning to stderr. The page shows no warning: the header's **Changes not saved** is about a save the server refused or never got (spec 0103). The commit is only on the container's disk, which Render drops on restart.
- **Workaround:** Check the model repo's history after an important session.
- **Requirements:** REQ-HOST-003, REQ-HOST-011 (planned)
- **Source:** code review, 2026-12-01; `cloud.py`. Tests: none. Proposed fix: specs/0024.

### BUG-026 — Saves are not atomic and not serialized with a pull

- **Severity:** low
- **Description:** View, layout, model, and state writes use `write_text` on the target file. A process that stops mid-write leaves a truncated file. The server handles requests on threads, and nothing serializes two writes to the same file. In hosted mode a `git pull --rebase --autostash` can run while another request is writing, because only the git commands hold the sync lock.
- **Workaround:** None needed in normal use. Avoid two people editing the same view at the same moment.
- **Requirements:** REQ-HOST-003, REQ-HOST-012 (planned)
- **Source:** code review, 2026-12-01; `app.py`, `cloud.py`. Tests: none. Proposed fix: specs/0024.

### BUG-027 — The chat adds elements by a second route

- **Severity:** low
- **Description:** `assistant/tools.py` `_add_model_element` and `system_explorer/model_edit.py` both add a stakeholder or a use case. They choose different files (`ModelElements.sysml` against `UseCases.sysml`), insert differently, and only the quick-add route rolls back a write that adds parser warnings. The tool's description offers `REQ-123` as a name, and its own check refuses any name that is not UpperCamelCase.
- **Workaround:** Use quick-add for a use case. Give the chat an UpperCamelCase name.
- **Requirements:** REQ-ASSIST-003, REQ-VIEW-011
- **Source:** code review, 2026-12-01. Tests: none for the difference. Proposed fix: specs/0023.

### BUG-028 — A second tab can save into the other project

- **Severity:** medium
- **Description:** The open project is one cookie per browser. If one tab shows project A and another tab opens project B, the first tab still shows A, and its next save is written into B: the cookie decides, and a save does not say which project it is for. A view with the same id is overwritten. The chat is guarded (a turn names its project and is refused with 409, REQ-ASSIST-018). View, layout, quick-add, and activity saves are not.
- **Workaround:** Keep one explorer tab per browser. After opening another project in a second tab, reload the first before editing.
- **Requirements:** REQ-PROJ-008
- **Source:** specs/0022, Known limit. Tests: none. A fix has every request from the page name its project, including the saves that copy a packaged example mid-request.

### BUG-031 — An interface to something outside the system is not on the Interconnections view

- **Severity:** low
- **Description:** Define the interfaces writes a `connection` for an interface between two chunks. An interface between a chunk and a context entity (a person, an external system, an environment) is in the model since spec 0113, as a connection in a definition that specializes `SystemContext`. The Interconnections view lists only the parts of the system, so it shows no line to the outside.
- **Workaround:** Add the outside element to a view of your own: the line is then drawn. Or read the activity's report, which lists each interface and where it is. The Context view still shows each interaction at the level of the whole system.
- **Requirements:** REQ-ACTV-009
- **Source:** specs/0026, Implementation notes; `methodology/system_architecture.py`; `SystemArchitectureTests.test_example_parses_with_parts_and_labelled_connections`

### BUG-032 — A hand-made view keeps the old need names after the rename

- **Severity:** low
- **Description:** The first apply after spec 0025 writes `stakeholder_needs.sysml` (package `StakeholderNeeds`) and removes `user_needs.sysml` (package `UserNeeds`). The Stakeholders and System requirements views are rewritten and keep their saved positions. A view the team made by hand still lists `UserNeeds::...` ids, so the needs disappear from that view.
- **Workaround:** Replace `UserNeeds::` with `StakeholderNeeds::` in that view file, or add the needs to the view again.
- **Requirements:** REQ-ACTV-005
- **Source:** specs/0025; FEATURES.md, Guided activities. Tests: none for hand-made views.

### BUG-033 — The seven guided activities are a provisional list

- **Severity:** low
- **Description:** The list of guided activities was set for testing before the selection for thesis Chapter 4 was made. Three methods are the tool's own steps and have no source in the INCOSE handbook or in Ulrich and Eppinger (the context diagram, the stakeholder needs, and the EARS statements). The method for operational scenarios is one the textbook gives for services. The mapping of each activity to the Reference Activity Repository has not been reviewed by the author.
- **Workaround:** None needed to use the tool. The `source` of each method in `methodology/product-development.yaml` says what it rests on.
- **Requirements:** REQ-ACTV-001, REQ-STK-002
- **Source:** specs/0025; specs/0026

### BUG-041 — The methodology example no longer matches its tests

- **Severity:** medium
- **Description:** 15 tests fail on `main` because `methodology/example` was changed by working in it. The stakeholder register lost the regulator and NEED-3 and NEED-4 (and its header comments), but `system_requirements.sysml` still derives REQ-3 and REQ-4 from them, so the explorer shows two "unresolved derive target" warnings. The activities carry test steps and lanes (`test7`, `Patryk`, `test1`, `sterp1`), and the Context view lists the abstract `ExternalEntity` as a member. Among the failing tests are `StakeholderAnalysisTests.test_example_parses_without_warnings`, every `test_apply_reproduces_the_example`, and the `test_check_example_is_done_and_does_not_write` tests.
- **Workaround:** Restore the example files from before the change, keeping the spec 0040 change (`views/traceability.json` in place of `views/default.json`), or run the activities again on the example and update the expected values.
- **Requirements:** REQ-STK-004, REQ-PROJ-005
- **Source:** specs/0041, Found, not changed.

### BUG-042 — A regenerated view is saved over with the explorer's copy of its members

- **Severity:** low
- **Description:** After **Add external entity** or a Stakeholders view edit, the server runs the method tool, which rewrites the view file with the members the method gives it. The explorer then adds the new element to its own copy of the view and saves that copy, so a member the tool dropped stays in the view (the example's Context view keeps `ExternalEntity` this way).
- **Workaround:** Remove the stray id from `views/<id>.json` by hand, or reload the page before the next edit.
- **Requirements:** REQ-VIEW-019, REQ-CTX-008
- **Source:** specs/0041, Found, not changed. Tests: none.

### BUG-052 — Projects already in the code repository still commit there

- **Severity:** low
- **Description:** A new hosted project is its own GitHub repository (spec 0095), so a save of that project does not push the code repository. A project already under `projects/` still commits the code repository. A save of one of those can still be rejected because the owner's laptop pushed the same branch, and the other way around. The workspace root is not a project, and startup creates none.
- **Workaround:** For new work, create a project (it gets its own repository). To move an existing project, follow the note in [docs/hosting.md](docs/hosting.md).
- **Requirements:** REQ-HOST-019, REQ-HOST-020
- **Source:** spec 0095. Not moved automatically.

### BUG-061 — The edit lease lives in one process

- **Severity:** low
- **Description:** The one-editor lease (spec 0101) is held in the memory of the server process. A restart drops it, and a second instance would grant its own lease for the same project. A browser that freezes timers in a background tab can also drop it after `LEASE_TTL_SECONDS` without a heartbeat. A save still in flight as the page closes can take a just-released lease again until that timeout.
- **Workaround:** Run a single instance, as the Render service does. After a restart, the next person to open the project becomes the editor.
- **Requirements:** REQ-HOST-023
- **Source:** spec 0101. Accepted for a single instance. Not a CRDT and not stored.

## Fixed

### BUG-062 — A new activity has actors and no subject

- **Status:** fixed
- **Description:** A use case made in the activity editor, with **Add use case** or in the chat had actors and no `subject`, which the pilot parser rejects. It now has the system as its `subject`, before the actors, and the page or the chat asks when the model does not say which element the system is. An edit of an older use case adds the missing subject; one that nobody edits does not change, and it warns. `verify`, `#derivation`, `#refinement` and `#trace` references with an unquoted hyphen now warn, as do the other spellings the pilot parser rejects. The guards and the `ScalarValues` import were fixed by spec 0105.
- **Requirements:** REQ-ACT-012, REQ-VAL-013
- **Source:** specs/0118, specs/0120; `UseCaseSubjectTests`, `ReferenceParserUseCaseTests`, `DialectSpellingTests`

### BUG-010 — Skipped constructs stay silent

- **Status:** fixed
- **Description:** A statement whose first word is a known keyword the tool does not draw was left out with no message. The header now shows how many statements no view shows, and a click lists them by file with the line and the first word. `--check` prints them too. The statements themselves are still not drawn; what is not drawn is BUG-005, BUG-006, BUG-007, BUG-009 and BUG-059.
- **Requirements:** REQ-VAL-006
- **Source:** specs/0119; `SkippedStatementTests`, `SkippedStatementDomTests`

### BUG-063 — An element with an unquoted short id was dropped

- **Status:** fixed
- **Description:** The parser read a short id only in single quotes, so `part <L1> lamp : Lamp;` and `requirement <R1> Bright : Req;` were not nodes and gave no message. Both forms are standard and both are read and drawn now.
- **Requirements:** REQ-PARSE-002, REQ-VAL-006
- **Source:** specs/0119; `SkippedStatementTests.test_a_short_id_without_quotes_is_drawn`

### BUG-064 — On Windows, a project repository refused every save

- **Status:** fixed
- **Description:** Where the explorer runs on Windows and a project has its own repository, a save, a baseline and a rename failed with "refusing to commit outside model/". The path was written `model\Project.sysml` and compared with `model/`. Paths in the repository now always use `/`. The hosted service runs on Linux and was not affected.
- **Requirements:** REQ-HOST-020
- **Source:** specs/0095; `cloud.py`; `ProjectRepoTests.test_a_save_leaves_files_outside_the_model_folder`, `ProjectRepoTests.test_baseline_and_named_save_push_the_project_repo`, `ProjectRepoTests.test_renaming_keeps_the_repository_and_the_id`

### BUG-065 — On Windows, the checkout of a project that was not created stayed on disk

- **Status:** fixed
- **Description:** When the first push of a new project repository failed, the repository was deleted and its local checkout was not. Git marks its object files read-only, and Windows does not delete such a file. The checkout is now removed there too.
- **Requirements:** REQ-HOST-021
- **Source:** specs/0095; `project_store.py`; `ProjectRepoTests.test_a_failed_push_removes_the_new_repository`

### BUG-004 — Dialect the official parser rejects

- **Status:** fixed
- **Description:** The explorer read `actor def` and an unquoted hyphenated `satisfy` reference (`satisfy REQ-201;`) with no warning, and the pilot parser rejects both. Both are still read, so existing projects draw the same, and each one is now a validation warning with the file, the line, and the standard spelling. The third item, the older `perform action` swimlane block, was checked with the pilot parser and is accepted, so it is no longer listed as a dialect and does not warn. An activity edit of an older block no longer leaves `perform go.step;` in a subject, and no longer drops the use case's other older blocks. What the pilot parser then still rejected in the editor's output was BUG-062 (fixed).
- **Requirements:** REQ-PARSE-011, REQ-PARSE-008, REQ-ACT-009
- **Source:** specs/0102

### BUG-053 — Interconnections showed the parts and none of the connections

- **Status:** fixed
- **Description:** A `connect` path such as `driveSubsystem.torqueSensor` was resolved only at the first segment, so every connection ended on the subsystem. The interconnections view lists the nested parts, not those subsystems, and drew no lines. The path is now followed through each nested part usage. A port name after the last part stays on the label.
- **Requirements:** REQ-PARSE-020, REQ-ACTV-029
- **Source:** specs/0096

### BUG-054 — An activity said it was complete while the team was still adding entries

- **Status:** fixed
- **Description:** Define the interfaces was done with an empty system context, because the context rule passed when nothing was left unassigned. Identify stakeholders announced "complete … Next is …" after the first stakeholder: one stakeholder meets the exit rule, and the closing line was added whenever the reply did not end with a question mark. An empty context now keeps the activity open unless the register says `context: none`. The closing line is added only when the apply reports Status: done and the team confirmed the list (`complete: true` on the apply, or their last message).
- **Requirements:** REQ-ACTV-036, REQ-ASSIST-029
- **Source:** specs/0097

Spec 0100 fixed BUG-057, BUG-058, and BUG-060.

### BUG-057 — A short window hid the later review questions

- **Status:** fixed
- **Description:** All six review questions were in the dialog, and a window about 1366×640 showed about two and a half of them, so a reviewer could count five. The title now says `N of 6 answered`, and the introduction says there are six questions. The question texts are unchanged.
- **Requirements:** REQ-VIEW-058
- **Source:** spec 0100

### BUG-058 — A link copied early named no project

- **Status:** fixed
- **Description:** `?project=` was written only at the end of loading, after the model and the view were chosen. A link copied while the model was still loading, or from a project whose file did not parse, named no project. The address now gains the project id as soon as it is known, and keeps a view the link already names.
- **Requirements:** REQ-HOST-022
- **Source:** spec 0100

### BUG-060 — Standard mode showed CamelCase identifiers

- **Status:** fixed
- **Description:** A view showed an element's identifier (`MotorCutOffAt25KmH`) in Standard mode. Standard mode now shows that name as words. Expert mode still shows the identifier.
- **Requirements:** REQ-VIEW-059
- **Source:** spec 0100

Found by the exploratory test of spec 0041, and fixed there.

### BUG-043 — Deleting a lane's only step left a perform of it in the file

- **Status:** fixed
- **Description:** The old `actor { perform 'Step'; }` statement was kept as it was: a perform of a deleted step, at column 0, ahead of the other actors, which swapped the lanes.
- **Requirements:** REQ-ACT-006
- **Source:** specs/0041

### BUG-044 — A step in a new lane defined the person twice

- **Status:** fixed
- **Description:** `add-action` with a lane nobody had yet wrote `part def <Name>;` twice.
- **Requirements:** REQ-ACT-006
- **Source:** specs/0041

### BUG-045 — An apostrophe in a step name changed the name without saying so

- **Status:** fixed
- **Description:** The file was written without the apostrophe, but the edit checked and reported the name as typed, and a later edit that used that name failed.
- **Requirements:** REQ-ACT-006
- **Source:** specs/0041

### BUG-046 — The edit bars and the warnings banner covered the element tree

- **Status:** fixed
- **Description:** The activity and context bars sat over the tree and the legend; the warnings banner hid the tree's search box and kind chips, and Esc did not close it.
- **Requirements:** REQ-VIEW-021
- **Source:** specs/0041

### BUG-047 — A refused dialog lost what was typed

- **Status:** fixed
- **Description:** **Add need** focused the stakeholder list, so typing went nowhere; a missing field closed the dialog and the error showed on the bar. New view and Rename view used `prompt()` and took a name another view had.
- **Requirements:** REQ-VIEW-022
- **Source:** specs/0041

### BUG-048 — A view opened cut off, and a new entity landed out of sight

- **Status:** fixed
- **Description:** A camera saved in a wider window, or with the tree closed, opened with elements behind the tree or off the edge. A new external entity was placed far left of the arranged view, by the bar and by the context tool.
- **Requirements:** REQ-VIEW-023, REQ-CTX-009
- **Source:** specs/0041

Found in the live run of spec 0029, then fixed there. They are not open bugs.

### BUG-034 — The assistant claimed a write that did not happen

- **Status:** fixed
- **Description:** Asked to record the system requirements, the assistant replied that they were recorded and added the tool note "(Updated the model: Define system requirements.)" itself. No tool ran. The reply is now checked: a claimed write in a turn without one is sent back once, then marked, and a copied tool note is removed.
- **Requirements:** REQ-ASSIST-021
- **Source:** specs/0029

### BUG-035 — The assistant said a view existed that did not

- **Status:** fixed
- **Description:** Asked to show the activity diagram, the assistant said it was in the explorer without calling a tool. A prompt rule and the check of BUG-034 now cover it.
- **Requirements:** REQ-ASSIST-021, REQ-ASSIST-023
- **Source:** specs/0029

### BUG-036 — A long scenario ended with "I stopped"

- **Status:** fixed
- **Description:** Six steps took nine tool calls, more than the four rounds a turn had. The work was done and the reply said only that it had stopped. A turn has eight rounds, and one that runs out ends with a short answer from the model or a list of the changes.
- **Requirements:** REQ-ASSIST-022
- **Source:** specs/0029

### BUG-037 — A new scenario had no view

- **Status:** fixed
- **Description:** The use case was written, but no activity view, so the explorer did not show it. `scenarios_apply` writes the view, the chat opens it, and hosted mode commits it.
- **Requirements:** REQ-ACTV-016
- **Source:** specs/0029

### BUG-038 — Details said in an earlier message were left out of an apply

- **Status:** fixed (prompt rule)
- **Description:** The directions of the four people on the context were dropped, because the team gave them a message before the one that confirmed the list. The prompt now says an apply replaces the whole list and must carry every detail from the conversation. A model can still miss one; the check report shows each entity's direction.
- **Requirements:** REQ-ASSIST-023
- **Source:** specs/0029

### BUG-039 — The register stored `category: null`

- **Status:** fixed
- **Description:** A stakeholder without a category was written with `category: null`. It is now left out.
- **Requirements:** REQ-ACTV-004
- **Source:** specs/0029

### BUG-040 — Re-sending the stakeholder list dropped details

- **Status:** fixed
- **Description:** Adding one person by sending the list again removed the relation, category, description, and interacts the assistant left out for the others. A field left out now keeps the stored value, and a need keeps its primary need, importance, and statement.
- **Requirements:** REQ-ACTV-015
- **Source:** specs/0029


Decided by the author on 2026-12-01, then fixed in spec 0022.

### BUG-029 — Every sign-in and every local start created a project

- **Status:** fixed
- **Description:** Spec 0004 created an empty "New project" on each hosted sign-in and each start of a local workspace, and hosted mode committed it. A session lasts 7 days, so the model repo gained at least one empty project per person per week, and the project in use moved down the list. The tool now creates a project only when someone chooses **New project**. Sign-in opens the project that browser last had open, or shows the project list.
- **Requirements:** REQ-PROJ-001, REQ-PROJ-008
- **Source:** specs/0022

### BUG-030 — The chat offered suggestions from other projects

- **Status:** fixed
- **Description:** The lines under the opening message were fixed in the page: a nurse, a gardener and seedlings, and temperature-controlled fluid during a procedure. They came from three different models and appeared in every project. With no project open, the chat used the workspace root as its folder. The server now builds the suggestions from the open project's own state, the prompt names that project and forbids borrowing from another, and there is no chat until a project is open.
- **Requirements:** REQ-ASSIST-018, REQ-ASSIST-019
- **Source:** specs/0022

Found in a code review, then fixed in spec 0017. They are not open bugs.

### BUG-020 — A locked project could be read from another project

- **Status:** fixed
- **Description:** In hosted mode, `GET /api/doc?path=../../<file>` from an unlocked project returned a file of a password-locked project, and `.git/config`. The route accepted any file inside the clone. The same reach existed from the root model into `projects/<id>/`, through `/api/doc`, `/api/browse`, and the files the chat reads. A lock now follows the file: a file inside a locked project is refused until this session has entered that project's password. `.git` is never served or listed. The chat skips `projects/` while the root model is open.
- **Requirements:** REQ-HOST-010, REQ-ASSIST-015
- **Source:** specs/0017

### BUG-021 — The local server answered any caller

- **Status:** fixed
- **Description:** The local explorer has no sign-in and did not look at `Host` or `Origin`. A page on another site, open in the same browser, could `PUT` a view or `POST` a model edit. `GET /api/doc` served any absolute path on the disk, so a DNS name pointed at 127.0.0.1 could have read local files. The local explorer and the local assistant now refuse another host name and a write from another origin, and the documentation route serves only the model folder and files a documentation link names.
- **Requirements:** REQ-CLI-003, REQ-CLI-004
- **Source:** specs/0017

### BUG-022 — A chat reply could add an attribute to the page

- **Status:** fixed
- **Description:** The chat panel escaped `<`, `>`, and `&` and then placed a link target inside `href="…"`. A target containing a quote closed the attribute, so `[notes](x" onmouseover="location=name)` became a live event handler. The reply is model output, and the model reads text files from the model folder. Quotes are now escaped and only `http(s)` targets become links.
- **Requirements:** REQ-ASSIST-014
- **Source:** specs/0017

### BUG-023 — One test failed on Windows

- **Status:** fixed
- **Description:** `AssistantTests.test_se_data_dir_overrides_model_folder` compared a path string with `"/data/models"`, which is `\data\models` on Windows. The test compares paths now. The product code was right. Nothing ran the suite on Windows before a merge (BUG-012).
- **Requirements:** none
- **Source:** specs/0017

### BUG-003 — Some write routes did not reject bad JSON

- **Status:** fixed
- **Description:** `POST /api/layout`, `POST /api/views`, and `PUT /api/views` parsed the body without a handler, so a body that was not JSON dropped the connection with a traceback. No route limited the body size. Every write route now reads its body through one function: 400 for a body that is not JSON or not an object where one is stored, 413 above 32 MB, and nothing is written first.
- **Requirements:** REQ-CLI-002
- **Source:** specs/0017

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

### BUG-049 — Revert, Delete view and New conversation did nothing in some embedded browsers

- **Status:** fixed
- **Description:** The three commands asked through the browser's `confirm()`. Some embedded browsers block that dialog and answer "no" without showing it, so the command was dropped with no message. They now ask in the page's own dialog (`askConfirm`).
- **Requirements:** REQ-VIEW-029, REQ-VIEW-005
- **Source:** specs/0046

### BUG-050 — Esc left an activity Connect waiting, and a selected step was not outlined

- **Status:** fixed
- **Description:** In an activity view, Esc cleared the selection but left **Connect** waiting for its second click, so the next click on a step drew a connection nobody asked for. The selection outline was also not drawn on a step or a decision, because the style of the step came later in the sheet than the style of the selection. **Fit** was drawn at the size of the **+** glyph for a similar reason. Esc now ends the Connect, and the selection and pointer styles come after the styles of every kind of element.
- **Requirements:** REQ-VIEW-028, REQ-VIEW-031, REQ-VIEW-004
- **Source:** specs/0046

### BUG-051 — Opening an activity could make a second view of it

- **Status:** fixed
- **Description:** Define operational scenarios wrote `views/activity-<use case>.json` while the page held an older list of views. Opening the activity then posted a new view, and the server saved it as `activity-<use case>-2.json`: two views of one activity, each with its own positions. The server now answers with the view already on disk.
- **Requirements:** REQ-VIEW-050, REQ-ACTV-016
- **Source:** specs/0079

### BUG-055 — A deferred need looked empty

- **Status:** fixed
- **Description:** Deferring a need stored the reason only in `process/system_requirements.yaml` and the state file. `system_requirements.sysml` never received it, so the requirements table could only say that no requirement was derived from the need. Apply now writes `comment … about <need> /* Deferred: <reason> */`, the parser records the reason on the need, and the table shows it. A requirement still traces to one need.
- **Requirements:** REQ-SYSREQ-006, REQ-PARSE-021, REQ-VIEW-056
- **Source:** specs/0098

### BUG-056 — What changed treated a renamed requirement as added and removed

- **Status:** fixed
- **Description:** A snapshot was keyed by the qualified name and stored only a hash, so renaming `MotorCutOffAt25KmH` to `MotorCutOffAt45KmH` while keeping `REQ-1` was one added element and one removed element, and a dropped verification method could not be named. The verification method, success criterion and rationale also lived only in the register, so they were not in the model the diff reads. An element with a short id is now matched by that id, and the row names the old and new text, name, and attributes. Older baselines still load.
- **Requirements:** REQ-SYSREQ-007, REQ-VIEW-057
- **Source:** specs/0098, specs/0099

### BUG-078 — An activity could be called done while an exit check was open

- **Status:** fixed
- **Description:** Decompose the system could finish while a system requirement was satisfied by nothing, and a stakeholder with category unset was counted as needing a need. Completion now follows the exit checks only. The server refuses a completion request that the checks do not pass and names the open checks. A missing power or communication part is not a check.
- **Requirements:** REQ-ACTV-040, REQ-ACTV-041
- **Source:** specs/0114, specs/0115

### BUG-079 — A need's text was shown twice

- **Status:** fixed
- **Description:** A need written with the same sentence as its doc and as `attribute statement` was drawn twice. The text is written once, and a statement that repeats the doc is hidden.
- **Requirements:** REQ-ACTV-041
- **Source:** specs/0115

### BUG-080 — The new-project placeholder stayed as the description

- **Status:** fixed
- **Description:** "A new project. Say what the system is, in a sentence or two." was written into a project that had no system part and then counted as a description. New projects omit it. It does not count as a description, the Overview warns while it remains, and Describe the project replaces it.
- **Requirements:** REQ-ACTV-042
- **Source:** specs/0116

### BUG-081 — New boxes were placed on top of boxes already there

- **Status:** fixed
- **Description:** A new stakeholder, context entity or benchmark product could be given the same position as a box already placed, and there was no way to separate them without dragging. Auto-arrange moves only the overlapping boxes. Saved positions stay until that click.
- **Requirements:** REQ-ACTV-043
- **Source:** specs/0117

### BUG-083 — An edit of a scenario left the activity open

- **Status:** fixed
- **Description:** After every step was connected in the diagram, the check passed and the Overview stayed on "2 of 3 exit rules met". The assistant said that everything was done. An edit now records the status, and a reply cannot call an open activity done.
- **Requirements:** REQ-ACT-013, REQ-ASSIST-032
- **Source:** specs/0123

### BUG-084 — The assistant broke the order of a scenario

- **Status:** fixed
- **Description:** A decision that was sent again was added a second time, with wrong arrows such as `merge2` then `start`, and each retry made it worse. In a new session Undo was disabled. The same edit now changes nothing, impossible arrows are refused, and a chat turn is one Undo step.
- **Requirements:** REQ-ACT-014, REQ-ASSIST-037
- **Source:** specs/0123

### BUG-085 — A rename in the chat made a new element

- **Status:** fixed
- **Description:** The assistant had no rename tool. It added an empty element with the new name and said that the rename was done. The empty element was then a second box on the Traceability view.
- **Requirements:** REQ-ASSIST-033
- **Source:** specs/0123

### BUG-086 — A reversed interface became two

- **Status:** fixed
- **Description:** The new direction was added beside the old one. A remove with the item in other words was refused, and the old one stayed.
- **Requirements:** REQ-ASSIST-034
- **Source:** specs/0123

### BUG-087 — The linked view was lost

- **Status:** fixed
- **Description:** A link with `?view=` opened the Overview and lost the view when the name screen or the project list came first.
- **Requirements:** REQ-VIEW-071
- **Source:** specs/0123

### BUG-088 — Auto-arrange missed overlapping boxes

- **Status:** fixed
- **Description:** It looked at one column at a time. It said that nothing overlaps while boxes did, and moved boxes that did not.
- **Requirements:** REQ-ACTV-043
- **Source:** specs/0123

### BUG-089 — The end of an activity was under a step

- **Status:** fixed
- **Description:** The end was drawn in the row of the last step and could be covered. A step with no arrow was not drawn at all.
- **Requirements:** REQ-ACT-015
- **Source:** specs/0123

### BUG-090 — The assistant deferred needs on its own

- **Status:** fixed
- **Description:** It deferred needs the team had not mentioned and made up the reasons.
- **Requirements:** REQ-ASSIST-035
- **Source:** specs/0123

### BUG-091 — The Traceability view left parts out without a word

- **Status:** fixed
- **Description:** A part that satisfies no requirement is left out on purpose (spec 0062), but nothing said so. A note now names these parts.
- **Requirements:** REQ-VIEW-070
- **Source:** specs/0123

### BUG-092 — The chat repeated notes and showed its instructions

- **Status:** fixed
- **Description:** The same note was shown once per tool call, and a reply could contain the text of the tool instructions.
- **Requirements:** REQ-ASSIST-036
- **Source:** specs/0123

### BUG-093 — The chat was out of date after a rename or a reload

- **Status:** fixed
- **Description:** The header stayed on a finished activity after a rename, and the reply buttons were missing or old after a reload.
- **Requirements:** REQ-ASSIST-037
- **Source:** specs/0123

### BUG-094 — Names, labels and attributes were hard to read

- **Status:** fixed
- **Description:** Lane headers were in CamelCase, a long name broke inside a word in the views panel, connector labels said the type twice and covered each other, and a benchmark box showed `lesson : String` and text outside its border.
- **Requirements:** REQ-VIEW-069
- **Source:** specs/0123

### BUG-095 — Small errors in names, counts and requests

- **Status:** fixed
- **Description:** A connection was named `rechargesTheCarrierSBattery`, the assistant counted outside interfaces as internal, and the local tool answered `/auth/me` with 404.
- **Requirements:** REQ-ACTV-045, REQ-HOST-026
- **Source:** specs/0123

### BUG-096 — The assistant claimed a change no tool wrote

- **Status:** fixed
- **Description:** A reply could say an arrow was removed, a requirement was recorded, or an interface was reversed when nothing was written. "Removed" and "reversed" were not treated as claims, and a second claim quoted the check and could say an earlier turn had written it.
- **Requirements:** REQ-ASSIST-021
- **Source:** specs/0124

### BUG-097 — Requirement ids were paired with the wrong names

- **Status:** fixed
- **Description:** The prompt did not list requirement and need ids, so the assistant attached one id to another requirement's name.
- **Requirements:** REQ-ASSIST-038
- **Source:** specs/0124

### BUG-098 — Auto-arrange was missing on Decomposition

- **Status:** fixed
- **Description:** Overlapping component boxes on the Decomposition view stayed overlapped, and the Auto-arrange button was hidden on that view.
- **Requirements:** REQ-VIEW-072
- **Source:** specs/0124

### BUG-099 — ?view=overview said the view was missing

- **Status:** fixed
- **Description:** A link with `view=overview` was treated as the name of a view file, so the page said that view is not in the project.
- **Requirements:** REQ-VIEW-073
- **Source:** specs/0124

### BUG-100 — Expert mode broke activity names in the views panel

- **Status:** fixed
- **Description:** The views panel showed `ProduceDrinkingWater` and wrapped it in the middle of the identifier.
- **Requirements:** REQ-VIEW-073
- **Source:** specs/0124

### BUG-101 — A reply was only the status line

- **Status:** fixed
- **Description:** After a tool wrote, the reply could be only "Updated the model: …", and a yes-or-no question with no replies line had no buttons for a reload to restore.
- **Requirements:** REQ-ASSIST-040
- **Source:** specs/0124

## Checked, and not current

These TODO.md notes are already addressed. They are not open bugs.

- Unresolved references are no longer silent. The edge is dropped and a warning is shown (REQ-PARSE-005, REQ-VAL-002).
- A legend is drawn (REQ-VIEW-006).
- `ibd def` and `use case useDiagram` are not parsed (`UseCaseParserTests.test_use_diagram_dialect_is_no_longer_parsed`).
- The activity diagram and direct editing shipped in specs 0002 and 0006.
- Hosted mode exists (REQ-HOST-001). A VS Code or Cursor extension does not; that remains FEAT-035.
- Book trace forms are parsed. `#derivation connection` with `end #original` and `end #derive` is a derive edge. `#refinement dependency` and `#trace dependency` are refine and trace edges (REQ-PARSE-015, spec 0013). BUG-008 is fixed. `#derivation dependency` was already REQ-PARSE-004.
- A project created before spec 0100 keeps `NewProject.sysml` and `NewProjectContext.sysml`. Those files still open. A new project is `Project.sysml` and `ProjectContext.sysml`. Nothing migrates the old names (REQ-PROJ-015).
