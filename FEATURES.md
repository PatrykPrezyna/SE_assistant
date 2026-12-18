# System Explorer — feature reference

Complete, always-up-to-date reference of what the explorer parses, renders,
validates, and serves. Written to be loaded as context by an LLM coding
agent working on this tool or on a model viewed with it (humans welcome
too). Getting started is in [README.md](README.md); setup, troubleshooting,
and developer workflow are in [docs/](docs/). Stable requirement ids are in
[REQUIREMENTS.md](REQUIREMENTS.md). Open defects are in
[KNOWN_BUGS.md](KNOWN_BUGS.md). The backlog is
[ROADMAP.md](ROADMAP.md).

## CLI

```
system-explorer <folder> [--port 8199] [--no-open]
```

- `<folder>` — every `.sysml` file directly inside it (not recursive —
  subfolders are ignored) is merged into one model, so cross-file
  references (e.g. `satisfy`) resolve.
- `--port` — HTTP port, default 8199. `--no-open` — don't open the browser.
- `--print` — dump the parsed model as JSON and exit (debugging aid).
- `--version` — print the version and exit; no folder is needed (spec 0109).
- `--check` — run only the validation: print every warning (see
  **Validation**) and exit nonzero if there are any, usable as a
  pre-commit/CI gate. It also prints each statement no view shows
  (`not shown: <file>: line <n>: …`); those do not change the exit code.
- `--review-email <address>` — show the **Review** form of the expert
  review; its answers are e-mailed to `<address>` (see **Expert review
  form**). The default is the `REVIEW_EMAIL` environment variable, else
  the address in `review.py` (`DEFAULT_ADDRESS`); `off` hides the form.
- `--workspace` — treat `<folder>` as a workspace (see **Projects**). A
  folder with no `.sysml` files does this even without the flag. Starting
  a workspace creates nothing: the newest project opens, and with none
  yet the page offers **New project**.
  `--check` and `--print` never create a project; they still
  read the `.sysml` files directly in `<folder>`.

Each View is saved to `<folder>/views/<id>.json` (including activity
Views); everything else (documentation links, the element tree panel, the
active View) is saved to
`<folder>/layout.json`. Both formats carry a `version` field (currently
`1`); older files without it are treated as version 1 on load. Keys older
versions wrote to `layout.json` (`ibdOwner`, `mode`, `ucdOwner`,
`activityOwner`, `drilldownNodes`, `drilldownHiddenEdges`, `drilldownView`)
are ignored on load and dropped on the next save (`STALE_LAYOUT_KEYS` in
`viewer.html`), as is a leftover `home` flag.

Validators that ship with the package (setup in [docs/validation.md](docs/validation.md), *Setting up the
validation parsers*):

- `python -m system_explorer.official_check <folder>` — the OMG pilot
  implementation (reference parser) via its Jupyter kernel; must run under
  the python of the conda env that has the kernel. The folder is checked
  as one unit, so files may refer to each other in any order, and each
  message names its file and the line in that file (REQ-VAL-009).
  `--json FILE` also writes the result as JSON, only when the check finished.
- `python -m system_explorer.jamied_check <folder-or-file>` — the JamieD
  `sysml-v2-lsp` community parser; needs Node.js and the VS Code/Cursor
  extension.

## Parsing (`src/system_explorer/app.py`, REQ-PARSE)

Pragmatic regex/brace-based parser (not a full KerML grammar). Supported:

- `package` (incl. nested packages; nested package path shown in node header,
  and every node carries its full `packagePath`, used to group the element
  tree below)
- `part def` / `requirement def` / `item def` / `action def` / `port def` /
  `actor def` / `use case def`, including `abstract` (name rendered italic)
  and specialization `:> Super`
- attributes: type, `default` value, and `:>>` redefinitions with `= value`
- nested part usages (`part servo : ServoDrive`), including `:>>` redefinitions
  and attribute redefinitions inside them (e.g. `mechanics` length overrides).
  Multiplicity after the type is kept (`part csfDrain : CsfDrain [0..1]` →
  compartment text `csfDrain : CsfDrain [0..1]` and a composition edge).
  Each part entry is `{"text": "name : Type", "attrs": [nested redefs]}` so the
  viewer can filter nested attribute lines independently.
- the word `specializes` for `:>`, `redefines` for `:>>`, a usage with more
  than one type (`part surgeon : Surgeon, Person;`, one typing edge each),
  and a `doc` with a name (`doc Purpose /* ... */`), which the detail sheet
  shows under its name (spec 0113, REQ-SSOT-008)
- top-level usages (`part robotArm : RobotArmSystem`, requirements with
  `<'REQ-123'>` short names) and their `doc /* ... */` text
- comments (`//`, `/* */`) are stripped; `doc` bodies are preserved
- `connect a.b to c.d;` / `connection name : a.b to c.d;` inside a `part def`
  body (standard SysML v2, plus the shorthand `connection` spelling) —
  wires two part usages together; the connection's owner is the enclosing
  `part def`, and it surfaces as a **connector** edge (see below).
- `actor x : Def` / `subject x : Def` nested in a `use case def` — the
  use case's participants; each becomes an **association** edge (see
  below).
- A `use case def` or `action def` body can be the activity itself.
  Steps are `action` usages. Who performs a step is `perform <step>;`
  inside that person's `actor` (or `part`) usage — one swimlane per
  person. Order is `first <step> then <step>;`. A choice is `decide` /
  `merge` with `if <guard> then` / `else`. Parallel work is `fork` /
  `join`: the `then`s that follow a fork all leave the fork. An item
  flow (`flow source.item to target.item` with `out item` / `in item` on
  those actions) is read and kept when the activity is edited, but it is
  not drawn and cannot be added (spec 0031). See Activity diagrams.
- `perform action Name { action a { doc /*…*/ } first start; then a; then done; }`
  nested inside a `part def` or `use case def` — the older way to declare
  an activity for that def. Role usages elsewhere in the same def may
  assign actions to lanes with `perform Name.action;` on `part`,
  `ref part`, `actor`, or `subject` (all but plain `part` are reference
  usages — swimlane-only, no usage node and no composition edge; see
  Reference usages). Still read, so existing models keep their diagrams.

Relationships extracted as edges:

- **specialization** (`:>`) — solid line, hollow triangle at the parent
- **composition** (nested `part x : Def` usage) — filled diamond at the
  owner, edge labeled with the role name
- **typing** (usage `: Def`, including a nested `port x : Iface` — a port is
  typed by its interface def, not "contained" the way a part is, so it does
  not get a composition diamond) — dashed line, open arrow at the definition
- **satisfy** (`satisfy REQ-123;` or the spec-compliant quoted form
  `satisfy 'REQ-123';` inside a def — the quoted spelling is the only one
  the official SysML v2 parser accepts for hyphenated names) — dashed
  line, open arrow at
  the requirement, «satisfy» label. The reference is resolved by element name
  or requirement short name (`<'REQ-123'>`), including across files when
  several models are loaded; an unresolved reference drops the edge and
  emits a validation warning. An edge only renders when both endpoints are
  members of the active View (see Views below).
- **verify** (`verify requirement 'REQ-123';` inside `objective { }` on a
  `verification def`, or as a direct statement) — dashed blue line, open
  arrow at the requirement, «verify» label. Same name resolution as satisfy.
  A verification case is a design-verification method, not a requirement.
- **association** (use case ↔ actor / subject) — plain purple line, no
  arrowhead, from an `actor x : ActorDef` / `subject x : SubjectDef` usage
  nested in a `use case def` (the SysML v2 spelling — e.g. CoolSpine's
  `DeliverTherapeuticCooling` body), labeled with the role name. Renders in
  the block definition diagram whenever both ends are View members. Two
  roles of the same type in one use case give one edge, not two.
- **connector** (a `connect`/`connection` statement inside a `part def`
  body) — green line, ball at both ends. When the connection has a `doc`,
  that text is the label (the context diagram uses it for the interaction
  line), followed by what its attributes `direction`, `kind` and
  `incidental` say (`Switching signal (signal)`). A definition can connect
  the parts it inherits. Otherwise the label is the connection name and the two port names
  (`name · fromPort · toPort`). The statement wires
  two *usages* together (e.g. `pump.out to valve.in`), but that's really a
  relationship between the part defs those usages are typed by, so it's
  resolved to those defs and surfaced as an edge between them — it renders
  in the block definition diagram whenever both defs are members of the
  active View, same as any other edge — build a View containing the
  connected part defs to see them; no separate diagram type is needed.
  A dotted path is followed through every nested part usage
  (`driveSubsystem.torqueSensor` ends on the sensor, not on the subsystem
  the first segment names). A segment after the last part stays the port
  name on the label (`powerSubsystem.batteryPack.out`). Spec 0096,
  REQ-PARSE-020.

### Usage nodes — one element per part usage

A nested `part x : Def` is an element in its own right, not just a
reference to `Def`: `part inputTempSensor : Thermistor` and `part
outputTempSensor : Thermistor` are two distinct parts of their owner. So
besides the owner→def composition edge, every part usage also gets:

- a **node** of its own, id `Owner::role` (e.g.
  `CoolSpineSystem::FluidReservoir::inputTempSensor`), header showing
  only the role name (not `role : Type` — type is on the typing edge;
  see [NOTATION.md](NOTATION.md) N3), carrying that usage's own
  `doc` and its `:>>` attribute redefinitions. It reports `usageOwner`
  (the def that declares it) and `usageType` (the type name as written).
  Canvas fill and tree-dot color match `part def` (no usage tint).
- a **composition** edge owner → usage node (unlabeled — the node itself
  carries the role name) and a **typing** edge usage node → def.
- for a `connect`/`connection`, a second **connector** edge between the
  two usage nodes at the ends of the path, alongside the def-level one.
  A nested path uses the innermost usages (`DriveSubsystem::torqueSensor`),
  not the first segment. This is the only way to tell the ends apart when
  both roles have the same type (a def-level self-loop otherwise).

Both levels coexist, and a View picks whichever it wants:

- Def level (the default) is unchanged — auto-seeded Views contain defs
  only, so existing Views keep working and nothing appears twice.
- Usage nodes are opt-in: a View lists them when the activity that
  writes it does.
- **Singleton collapse (viewer only):** if a part def has exactly one
  usage in the model, and that usage has the def's name (ignoring case) and
  no short id, attribute, part or `doc` of its own, it is omitted from the
  element tree; if both are View members, only the def box is drawn
  (see [NOTATION.md](NOTATION.md) N4, spec 0108). A single usage with
  another name or its own content, and each usage of a multi-usage type,
  is shown in the tree and on the canvas.
- A type-level edge is dropped from the canvas as soon as the usage node it
  stands for is **drawn** (not merely a View member), since
  `Reservoir ◆── inputTempSensor ▷ Thermistor` already says what
  `Reservoir ◆──(inputTempSensor)── Thermistor` said. The same applies to
  a connector whose two usage-node endpoints are both visible.

Port usages are unaffected: a `port x : Iface` still contributes only a
typing edge (see above), no usage node.

#### Reference usages (`ref part`, `actor`, `subject`)

A composite `part x : Def` declares that the owner *has its own* `x`. When
several defs each need to name the **same** instance — the surgeon in the
operational context is the same person as the surgeon in the clinical
activity — only one of them should compose it; the rest declare a
reference:

```
part def Context          { part surgeon : Surgeon; }          // owns it
part def ClinicalCooling  { ref part surgeon : Surgeon { … } } // refers to it
```

A `ref part` (and likewise `actor` / `subject`) contributes **no usage
node, no composition edge, and no line in the owner's box** — only its
`perform Name.action;` swimlane assignments are read. Without this, each
context would add another `…::surgeon` node, the type would no longer be a
singleton, and the same person would appear several times in the tree and
on the canvas.

Exception: an `actor` / `subject` usage nested in a **`use case def`**
also emits an **association** edge from the use case to that role's type
(see association under Relationships above). `ref part` never does —
it remains a pure reference.

### Dialect notes — non-standard constructs

The official reference parser (see docs/validation.md, "Setting up the
validation parsers") rejects some spellings the explorer still reads. Each
one draws as before, and each occurrence is a validation warning with the
file, the line, and the standard spelling (specs 0102 and 0120,
REQ-PARSE-011, REQ-VAL-013). So it shows in `--check` (which then exits
nonzero), in the toolbar warning list, and after every assistant tool that
writes the model. The code is `spelling.py`.

| Read | Standard spelling |
|---|---|
| `actor def X` | `part def X`, used as `actor x : X;` or `subject x : X;` |
| a hyphen without quotes in a reference: `satisfy REQ-201;`, `verify REQ-201;`, either end of `#derivation dependency`, of `#refinement dependency` and of `#trace dependency`, an end of a `#derivation connection` | quotes around the segment: `satisfy 'REQ-201';`, `Reqs::'REQ-201'` |
| a reserved word as a name (`part filter : Filter;`) | `part 'filter' : Filter;` |
| a name that starts with a digit or has a letter outside A to Z | quotes |
| `verify X;` outside the `objective` of a verification def | `objective { verify X; }` |
| `verify X by Y;` | `verify X;` |
| `satisfy X;` or `verify X;` where X is a requirement **definition** | `satisfy requirement : X;` |
| a derivation connection that ends at a requirement definition | `#derivation dependency from <derived> to <original>;` |
| `actor` or `subject` in an action | `ref part x : X;` |
| `stakeholder` outside a requirement | the same line in the requirement |
| `actor`, `stakeholder` or a parameter with no `subject` before it | the `subject` first |
| a second `subject` | one subject |
| a part, item, action or other usage in a port | `ref part x : X;` |
| `connection c : a to b;` | `connection c connect a to b;` |
| `if` or `else` that does not stand right after its `decide` | right after it |
| a guard of several words (`if battery low then …`) | one name, declared: `attribute batteryLow : Boolean;` |
| a value of several words, or a number with a bare unit | `"very light"`, `120 [mm]` |
| a `first` or `then` to a `fork`, `join`, `merge` or `decide` with no name | give it a name |
| `flow a to b;` | `flow a.item to b.item;` |
| `part :>> <'x'> y;` | `part <'x'> :>> y;` |
| a comma at the end of a list (`part def X :> A, ;`) | no comma |
| a statement without `;`, or a `;` that ends nothing | one `;` |
| `import X::*;` | `private import X::*;` |

In a qualified name only the segment that needs it is quoted. An unquoted
name with no hyphen (`satisfy R1;`) is standard and does not warn. A
statement the explorer does not read gets no dialect warning; it is in the
list of statements that are not shown (see Validation).

**What still gives no warning** is not a spelling, and takes the meaning of
names to find: a name used without the `import` of its package, a name in a
guard or a value that nothing declares, a type of the wrong kind, a name
that an element inherits and declares again, and `#derivation`,
`#refinement` or `#trace` without the import of its library. The official
parser finds those.

The older swimlane block, `perform action <name> { … }` with
`perform <name>.<step>;` in each role, is **standard**: the pilot parser
accepts it (checked 2026-12-14, spec 0102), so it does not warn. Only the
explorer's reading of it as swimlanes is its own. New activity edits write
the newer form (`perform` inside the actor, `first`/`then`, `fork`/`join`,
`decide`/`merge`, `flow`). An edit to an activity held in an older block
rewrites that block in the newer form. A `subject` or `ref part` lane
keeps its keyword, and another older block in the same use case stays as
written.

Nothing in the tool writes one of these spellings, and the explorer never
rewrites a model on its own. The activity editor writes the guards of a
decision right after its `decide`, and reads them there and after the
succession that leads to the decision (spec 0105). A new use case has the
system as its `subject` (spec 0118, see Activity diagrams).

`#refinement dependency`, `#derivation connection`, and
`#trace dependency` are parsed and drawn (REQ-PARSE-015). A
`#derivation dependency` is also parsed. A Masterclass part-based `perform`
other than the swimlane forms above is not. Constraint bodies, a
`ScalarValues` or `SI` import, a `DS_Views` view declaration, and an
initial `transition … start then …` with no source state are skipped
without a warning (REQ-PARSE-014). Except for the imports, they are in the
list of statements that are not shown (spec 0119).

No longer supported (removed in 0.1.0, as part of moving the dialect to
standard SysML v2): `use case useDiagram Name for Subject { ... }` blocks
and their use case diagram drilldown, and earlier `ibd def X of Owner`.
Such a block now starts with a known keyword, so it is skipped like any
other unrendered construct, and is in the list of statements that are not
shown. Model use cases as a `use case def` with
nested `actor` / `subject` usages instead; they render as association edges
in any View.

## Validation (`src/system_explorer/app.py`, REQ-VAL)

The parser double-checks what it read and reports problems as warnings —
so a diagram can't quietly look more complete or more correct than the
model is. Checked:

- **unbalanced braces** — an unexpected `}` (with its line number) or
  unclosed `{` at end of file
- **unrecognized statements** — a skipped statement whose first word is not
  a known SysML v2/KerML keyword is reported (catches keyword typos like
  `atribute`, and SysML v1 leftovers like `block`). Statements starting
  with a *known* keyword the tool doesn't render (`constraint`, `state def`,
  …) are legitimate model content and do not warn; they are counted and
  listed instead (see **Not shown** below). A `state` block that contains
  nested states is parsed (REQ-PARSE-010).
- **ambiguous names** — references are resolved by simple name (or
  requirement short name), so the same name defined in more than one
  package is flagged; resolution keeps the first definition. A fully
  qualified reference (`B::M`) always resolves exactly and is never
  ambiguous. Exact duplicates (same qualified name twice) are flagged too.
- **unresolved references** — a `satisfy`, `verify`, `stakeholder`,
  derivation (`#derivation dependency`), specialization (`:>`), typing,
  composition, or association target that doesn't resolve to any element.
  The edge is still dropped, but with a warning.
- **spellings the official parser rejects** — see Dialect notes.
- **names** (`names.py`, spec 0121, REQ-VAL-007) — a definition, a use case
  and a requirement are UpperCamelCase, a part usage is lowerCamelCase, a
  name contains no spaces, and the only usage of a part definition is named
  after it (`part battery : Battery`). Every `.sysml` file is checked,
  whoever wrote it. The warning gives the file, the line, the rule and a
  name that follows it: `M.sysml: line 4: the name 'hub_motor' breaks a
  naming rule: a definition is UpperCamelCase. A name that follows it:
  HubMotor.` Nothing is renamed, and a name never stops an edit on the page.
  Not checked: a step of an activity (`action 'Set Temperature'`), which is
  the label on the diagram; a short id; and a name that comes from a
  redefinition. An `attribute`, a port or another usage is checked for
  spaces only.

Warnings are surfaced in three places: the model JSON (`warnings` array in
`/api/model`, prefixed with the source file name where applicable), the
server console at startup, and the viewer — a **⚠ n** toolbar counter,
which expands into a banner listing every message (hidden entirely when
the model is clean). The banner starts right of the element tree, so the
tree's search stays usable, and Esc closes it. A warning that names an
element (`(from Pkg::Name)`) is a link: a click selects that element and
centres it, or says it is not on the open view (spec 0041).
`system-explorer <folder> --check` runs only the
validation and exits nonzero on warnings, for use as a pre-commit/CI gate.
These checks are intentionally lightweight; for reference-grade
diagnostics use the validators listed under CLI above.

**Not shown** (spec 0119, REQ-VAL-006). The header says how many statements
of the model no view shows, **n not shown**, beside the ⚠ counter, in both
modes and with the Overview or any view open. A click lists them by file,
each with its line and first word. The list is apart from the warnings: such
a statement can be correct, so it does not change the exit code of
`--check`, and the assistant is not told about it. A statement with a body
counts once. An open list lies above the edit bar of a view and beside the
chat panel. `/api/model` has the list as `skipped`: `{file, line, word,
text}`. A statement the parser does not know at all is in both lists.

In the list, for example: a constraint, a calculation, `state def`, an
interface def, an enumeration or metadata of the team's own, item flows with
their `in` / `out` items, a `ref part` with no step, and an element with a
quoted name that contains a space (BUG-059). Not in the list, because it is
no content or is shown in another way:

- `import`, comments and `doc` (a doc is on the detail card)
- the statements of an activity, which its diagram draws, with the attribute
  that declares a guard (the guard is on the arrow)
- the `subject` of a requirement, and the `objective` around a `verify`
- the attributes `direction`, `kind` and `incidental` of a connection (they
  are its label)
- the definitions the guided activities write: the value lists
  `StakeRelation`, `FlowDirection` and `InterfaceKind`, and the metadata
  defs. The values in use are on the labels and on the pages
- the deferred steps and constraints (`@DeferredStep`,
  `@DeferredConstraint`), which the assistant reports
- the life cycle concepts and the review of the requirements: the Life
  cycle view and the Review section show them (spec 0122). One of these
  records does count when the page cannot show it, because it is inside an
  element instead of in a package, or has an attribute the page does not
  know

An element that the model has and the open view does not include is not in
the list either; the element tree shows it.

**Official check on commit** (`background_check.py`, spec 0112,
REQ-VAL-010, REQ-VAL-011). **Set baseline** and **Save version** also start
the official parser, in the background: the save never waits for it and is
never undone by it. Edits and autosaves do not start it. A button beside
the ⚠ counter shows the result, and a click lists the messages with file
and line:

- `SysML: checking…` — running, or waiting for another check to end
- `SysML ✓` — the parser finished and reported nothing
- `SysML ✗ n` — it reported n problems
- `SysML: model changed` — the model was edited after the check
- `SysML: not checked` — the parser is not installed where the explorer
  runs, or the check did not finish; the list says which

There is no button before the first check after the server starts: results
are not kept on disk. The parser is looked up in the conda environment
`sysml`. `SYSTEM_EXPLORER_SYSML_PYTHON` names another python, and `off`
turns the check off. The hosted image does not contain the parser, so the
hosted site shows "not checked". `GET /api/official-check` returns `{state,
reason, problems: [{file, message}], stale}`, and `count` and `checkedAt`
after a check.

## Viewer (`viewer.html`, REQ-VIEW)

- drag elements to arrange them; drag to pan; mouse wheel zooms. On a
  touch screen a one-finger drag pans and a two-finger pinch zooms, including
  when the drag starts on an element and when the detail sheet is open
- **One look for the controls** (spec 0046). Colors, radii and shadows
  are CSS custom properties on `:root`. Every button has a hover state
  and, on keyboard focus, a focus ring. A dialog's confirming button and
  **Chat** are drawn as the primary action; a confirm that deletes is
  red. The save warning is a red pill with a dot. An element gets a heavier outline under the
  pointer, and a selected element or connection a soft halo; activity
  steps and decisions show the selection too. The canvas is a dot grid
  that pans and zooms with the diagram.
- **Keys** (spec 0046), outside a text field and with no dialog open:
  `+` or `=` zooms in, `-` zooms out, `0` fits the whole diagram, `1`
  sets 100 %, `?` opens Help (on the Overview too), and `Delete` or `Backspace` deletes
  the selected activity step or the selected stakeholder connection (the
  same as the bar's **Delete** and **Delete connection**; nothing
  happens when neither is selected). `Esc` clears the
  selection and also closes an open header menu and a **Connect** that
  is waiting for its second click.
- **Messages** (spec 0046). A short message ("Baseline set", "Changes
  reverted") is a toast at the bottom of the diagram for about two and a
  half seconds; the save warning is left alone. **Revert**, **Delete
  view** and the chat's **New conversation** ask in the page's own
  dialog, because some embedded browsers block the browser's `confirm()`
  and answer "no". Cancel, Esc and a click outside mean no; Enter
  confirms.
- **Connect** (activity view and Stakeholders view): while it waits for
  the second click, elements show a crosshair pointer and the bar's hint
  is drawn in the accent color.
- **Click to highlight**: left-clicking an element outlines it (red) and
  outlines every connection touching it plus the elements on the other end
  (blue) — a quick way to trace what's wired to what. Left-clicking a
  connection instead outlines that connection and its two endpoint elements.
  Click the background, or press Esc, to clear the highlight. It's a
  transient view aid, not saved to the layout file. On a **traceability
  view** (the view's name or id contains "trace", and it is not an activity
  view) the same click walks the whole thread instead of one hop: the
  selected element, every element reachable through satisfy, verify, derive,
  stakeholder, or association edges, and those edges, stay bright, and
  everything else on the canvas is dimmed. The detail sheet opens there
  too (spec 0086). Other views keep the one-hop highlight.
- **Save** (or Ctrl+S) persists the active View (membership, positions,
  pan/zoom, display options) and the global state (docs, tree panel, active
  View). The same write runs on its own about 400 ms after an edit, and
  as soon as an element drag ends: moving an element, changing membership,
  display options, hidden connections, a documentation link,
  or the tree panel.   Pan, zoom, pinch, and Fit on a project that is not read-only
  are stored in the browser at once (`localStorage` key
  `sx-camera:<project id>:<view id>`) and written to the view with the
  next diagram edit, when the page is hidden or left, or at most once
  per 30 seconds if the user only moves the camera. A camera stored as
  `x`, `y`, and `k` (the form the Context view file uses) is read as
  pan and zoom, so looking around that view uses the same camera as
  every other view and a later write does not store a blank transform. A burst is one write:
  the timer is not reset on every wheel tick, and the first write in a
  quiet period waits 1.5 seconds. A camera-only change does not warn on
  close. Panning the packaged example does not write, because a write
  copies the example into a project. Renaming a view, quick-add, activity
  edits (including an inline rename), and assistant model writes already
  save inside their own request. Hiding the tab or leaving the page flushes
  a write that is still waiting, including a camera change (`fetch` with
  `keepalive`). Closing a page that still has a diagram edit warns.
  Switching project or view saves first.
  The header says nothing while saving works. When a save fails it shows
  **Changes not saved** in red until a save lands (`#status`, spec 0103);
  Ctrl+S tries again. An edit the server refuses says why where it was
  made and does not show the warning.
- **Help** (`#helpBtn`, spec 0103), in the header, opens a popup with what
  each function does, how to share a view, and the keys and mouse
  gestures. The numbered picture of the page is at the top
  (`/user-interface.png`, the one the README shows), and each row carries
  its number. **Save version** and **Review** are listed where their button
  is shown. The bottom left of the popup reads **System Explorer X.Y.Z**,
  the version the server runs (`#helpVersion`, spec 0126).
- **Undo** and **Redo** sit on the toolbar as the icon buttons ↶ and ↷,
  named Undo and Redo for screen readers (also Ctrl+Z and Ctrl+Shift+Z,
  or Command on a Mac). One step is one edit: a move, a membership change,
  a display option, a documentation link, hiding a connection, one
  interview quick-add, or one activity-bar edit (a step, a lane, a
  decision, a fork, a rename, a delete). Undoing a quick-add
  or an activity edit puts the `.sysml` text back as well as the view.
  The shortcuts do nothing while the cursor is in a text field. The stack
  lives in the browser tab (about forty steps) and is cleared on reload.
  Creating, renaming, or deleting a view is not on it.
- **Revert** goes back to the last saved version: it discards every unsaved
  edit and re-reads `layout.json` and `views/*.json` from disk (by re-running
  the viewer's normal boot path), so the canvas, the active View and the
  display options all return to what **Save** last wrote. The button is **disabled while there is nothing to go back to**
  (`setDirty` drives it), and asks for confirmation, in the page's own
  dialog, before throwing work away. Revert is the "start over from the last Save" action; Undo is the
  step-by-step one.
- auto-layout for elements without a saved position (layered: parents above
  children, wholes above parts). There is no manual "re-layout everything"
  command: once a View is arranged by hand, the saved positions are the
  authored content, and a single click that throws them all away is a
  bigger foot-gun than it is a convenience
- **+**, **−**, and **Fit** sit on the diagram.
  **+** and **−** zoom around the center of the diagram that is still
  visible; **Fit** zooms to the whole diagram, in the part of the canvas
  that neither the tree, the zoom buttons nor the open chat covers, swimlanes
  included on an activity diagram (spec 0052). The wheel still zooms toward
  the pointer, and a drag pans. The buttons stay above the detail sheet, and
  below the header when the header wraps onto a second line (a phone).
  Between **−** and **Fit** the bar shows the zoom as a percentage; a
  click on it sets 100 %. Zoom stays between 10 % and 400 %. The wheel
  zooms in proportion to how far it turned: a mouse notch is about 16 %,
  and a trackpad's many small steps add up to the same instead of 10 %
  each (spec 0046)
- **Reload model** (under **More**) re-parses the folder's `.sysml` files
  without losing the arrangement (positions are keyed by qualified element
  name)
- **Display ▾** and **More ▾** are Expert-mode menus (spec 0044). They
  open below the header.
- **Display ▾** menu (per View, saved in the View's `options`):
  Defaults (a View that saved no value for an option): attributes, edge
  labels and docs on node on; parts, «part def» keywords and package paths
  off.
  - **attributes** / **parts** — show the respective compartments
    (attributes on, parts off by default).
    Attribute redefinitions nested under a part (e.g. `.length = 120.0`)
    follow *attributes*, and are also hidden when *parts* is off.
  - **«part def» keywords** — show «part def» / «requirement» / … in node
    headers (off by default)
  - **edge labels** — show composition role names and «satisfy» text on
    lines (on by default; **connector** edges always keep their label,
    except on the context view, where connectors have no label). A
    decomposition view (spec 0035) and a traceability view (spec 0045)
    draw no connector edges at all: the connections between logical
    elements are shown on the interconnections view. A decomposition
    view also labels none of its lines, whatever this option says
    (spec 0073): the box at the end of a line already names the part.
    In turn, an
    interconnections view (spec 0068) draws no composition edges: a
    subsystem's components are shown on the decomposition view
  - **package paths** — show the package line under the name (off by default)
  - **docs on node** — show `doc` body text in a compartment (on by default;
    documentation *links* still use the 📄 marker / context menu)
- The page chrome is a white header, the view
  name (in the views panel, which is not repeated as a heading), a light
  grid on the canvas, and the same zoom buttons. It carries no app title
  and no version label. The *browser tab* title still tracks the active
  View. The header fits on one row at 1400 pixels in Expert mode and at
  1280 in Standard mode; narrower, it wraps (spec 0041).
- The element tree, the legend, the Interview quick-add forms and the
  warnings banner share the left edge. With the tree open they all sit
  right of it (spec 0041).
- **One edit bar for every diagram (spec 0057).** The Activity,
  Stakeholders and Context views each show their edit bar at the top
  centre of the canvas, under the header and centred in the space the
  chat leaves free. Every bar looks and works the same: the buttons
  that add something come first, then a thin divider, then the buttons
  that act on the selection (disabled until something is selected), and
  last a hint that says what to do next. The hint turns the accent color
  while Connect waits for its second click and red on an error. Fit
  leaves room below a shown bar, so it does not cover the diagram.
- **Opening a view keeps it in sight.** The saved camera is a pan in
  pixels, so it can come from a wider window or a closed tree. When it
  would leave part of the diagram out of sight, a diagram that fits at the
  saved zoom is centred (zoom kept); one that nearly fits (saved zoom at
  most a quarter above the zoom that fits it) is fitted; a diagram the
  user zoomed into keeps its camera (spec 0041).
- **Form dialogs** (Add stakeholder, Add need, Add external entity, a
  new lane, a new activity, Rename step, Decision, Fork, New view, Rename
  view) focus the first empty text field. A missing required field or a
  refused value keeps the dialog open, with what was typed, and shows the
  reason inside it. The Decision and Fork dialogs suggest the lanes on
  the diagram; a new lane suggests the people already in the model.
- **Standard** and **Expert** mode (the **Expert** header button;
  specs 0044 and 0047) — see *Standard and Expert
  mode* below. The page always opens in Standard mode. Both modes edit. Selecting an element
  opens the detail sheet, a card in the lower right corner at every
  window width (spec 0086): a click or press on it (the card stays up
  while it is dragged), the element tree, a search, a link, a new
  element, or a rename.   The card's title leads with the element's short id, as in
  `REQ-1 Stop on command` in Standard mode and `REQ-1 StopOnCommand` in
  Expert mode, and shows no SysML keyword such as «part def»
  (specs 0091 and 0100); then its `doc`, its documentation link, **Stakeholders** (who states a
  need), **Needs stated** (on a stakeholder), **Derived from**, **Derived
  requirements**, **Requirements**, **Satisfied by**, and **Verified
  by**; a list with nothing in it is left out. A drag moves the element.
  The sheet's **Edit** button (spec 0072; hidden when the project is
  read-only or locked) opens a dialog with the element's **Name** and
  **Description**. OK writes them into the SysML text, in place: for an
  element of an activity, the field its description is (a need's or
  requirement's text, a context entity's interaction, otherwise its
  `doc`), after which the activities that read the changed files run
  again; for any other element, its `doc` and its identifier; for the
  project's system, the same edit as the chat's `edit_system` (the
  project is renamed too and the page reloads). A rename goes to every
  `.sysml` file that names the element, to the parts an activity named
  after it, to the scenario steps and the reviews that name it, and
  to the element's ids in every view and in `layout.json`, so it keeps
  its place and documentation link (spec 0113).
  The dialog starts from that field.
  A name that is not a SysML name or is taken, or a description with
  `/*` or `*/` (or over 2000 characters), keeps the dialog open with
  the reason. Undo and redo put the files back.
  On a traceability view the tap only highlights the thread, and on an
  activity view a tap on a step renames it.
  The
  sheet covers at most the bottom half of the screen and scrolls inside
  that half. Dragging the diagram does not close it, so the diagram can
  still be panned and pinched while the sheet is open. A tap on empty
  canvas, or **×**, closes it. In a window at least 900 px wide the
  sheet is a card 420 px wide at the bottom right (left of the chat
  panel when that is open) and the legend stays in view; a narrower
  window keeps the full-width bottom sheet (spec 0046).
- An empty View shows a centered hint: the method activity that owns it
  adds its elements (spec 0036). In a project with no elements yet (a new
  project), the hint says where to begin instead: "This project is
  empty. Open Chat to start with the stakeholders." (spec 0041), with an
  **Open Chat** button that opens the chat panel (spec 0046).
- An element an edit adds without a position (the context bar, the
  interview quick-add) goes beside the others on a side that is on
  screen: left, right, below, above, or else the free spot on screen
  nearest the middle of the diagram.
  When it is still out of sight, the canvas pans to it (spec 0041).
- parse errors are shown in a banner instead of a broken page
- A **legend** (bottom-left) explains the arrow styles for edge kinds
  currently visible. Human-friendly labels: specialization → **kind of**,
  composition → **consists of**, typing → **has type** (model edge kinds unchanged; [NOTATION.md](NOTATION.md)
  N6). Satisfy edges are drawn dark yellow so they stay distinguishable
  from typing without labels. **Derive** edges (a derivation dependency)
  are a brown dashed line labeled "derives from"; **refine** edges are a
  purple dashed line labeled "refines"; **trace** edges are a gray dotted
  line labeled "traces"; **stakeholder** edges
  (a `stakeholder` parameter on a requirement, SysML v2
  `StakeholderMembership`) are a solid clay line with no arrowhead,
  because a stakeholder is not a dependency. The line is labeled
  «stakeholder», plus the role name when it differs from the type
  name (e.g. «stakeholder» backup); the legend row is "«stakeholder» of
  requirement" ([NOTATION.md](NOTATION.md) N13). On a traceability view those labels, and the
  satisfy / verify / association labels, stay visible even when edge
  labels are off.
- The graphical deviations from textbook SysML are the notation profile in
  [NOTATION.md](NOTATION.md). That file is normative for how the Explorer
  draws; this page describes behavior and points
  at the rule ids.

## Standard and Expert mode (`viewer.html`, specs 0044 and 0047)

There is no reading mode. The page opens in **Standard** mode, which
already changes the model and the diagram. The **Expert** button in the
header (`#expertBtn`, `aria-pressed`) adds the building controls and
switches back.

- **Standard on every open.** The page always opens in Standard mode,
  whatever the project's `layout.json` holds (spec 0047). **Expert** is
  a choice for the page that is open: it lasts until the page is
  reloaded or closed, and switching project or **Revert** keeps it.
- **What Standard mode offers**: dragging elements; the activity bar and
  the activity direct edits (rename a step in place, move it between
  lanes, reorder it); the context bar (**Add external entity**); the
  Stakeholders-view bar; the right-click menu (open activity, rename,
  change description, documentation link, delete a
  stakeholder connection, remove an empty stakeholder lane); the interview quick-add bar on a use-case
  view; **Chat**; the views panel, **Help**, **Projects** (which
  also lists the examples), and renaming the project; **Undo** / **Redo**
  (writes are automatic); pan, zoom, **+** / **−** /
  **Fit**, and the detail sheet.
- **What Expert mode adds.** Controls marked `expert-only` and hidden by
  `body:not(.expert) .expert-only`: **Tree**, the **+** new-View button,
  **Save**, **Revert**, **Display ▾**, and **More ▾** (Reload model,
  Rename view, Delete view, Unhide connections). A View's saved Display
  options still apply in Standard mode; only the menu is hidden.
- **Not offered yet** in either mode: renaming any element other than an
  activity step, editing an element's `doc` text, and deleting a
  stakeholder, need, or external entity from the diagram.
- **Switching project** does not warn about the chat: each project keeps
  its own transcript in the browser (spec 0015), so switching back shows
  that conversation again.
- The element tree is on screen only in Expert mode *and* when the tree
  is open. `treeOpen` stays the user's own preference in Standard mode,
  so switching to Expert mode restores the panel as it was
  (`treeVisible()` in `viewer.html`).
- The empty-View hint is the same in both modes: the method activity
  that owns the View adds its elements (spec 0036).
- Expert mode is not saved (spec 0047). `layout.json` belongs to the
  project and is shared with whoever opens it, so a saved flag made
  Expert mode the way the project opened for everyone. The **Expert**
  button does not mark the layout as changed, and an `expertMode` key
  an older version wrote is ignored on load and dropped on the next
  save (`STALE_LAYOUT_KEYS`). The tree panel's own open/closed state
  (`treeOpen`) is still saved.
- **Interacts in words** (spec 0110). In Standard mode a stakeholder's
  `interacts : Boolean = true` is shown on the diagram as `interacts: yes`,
  and `false` as `interacts: no`. Expert mode shows the SysML line, and the
  file does not change. Other attributes are shown as written.
- **Names a person can read** (spec 0100). In Standard mode a CamelCase
  identifier is shown as words: `MotorCutOffAt25KmH` reads "Motor cut
  off at 25 km/h". A short acronym stays (`Display HMI`, `USB port`)
  and a unit stays a unit (`km/h`). A name of one word, and a name that
  already has a space, is left as written. Expert mode shows the
  identifier on the diagram, in the requirements table, on the detail
  card and its links, in What changed, and in the one-sentence summary
  above that list. The element tree and the edit dialog keep the
  identifier. The views panel spells an activity in words in both modes,
  so a long name wraps on spaces (spec 0124). The file
  stays UpperCamelCase (an element with a quoted name that contains a
  space is not drawn, and is listed under **not shown**; see BUG-059).

## Views panel and header (`viewer.html`, spec 0050)

- **The panel on the left** (`#nav`) is there whenever a project is
  open, on the Overview page and with any view open. It holds
  **Overview** (`#overviewBtn`) and, under **Views**, every View by name
  with its kind (Diagram, Activity, Traceability, Table) in `#navViews`. The
  open view is marked (`class="current"`, `aria-current="page"`). On the
  Overview page **Overview** is marked and the view that was open last
  keeps a quiet mark (`class="last"`).
- Clicking a view opens it (an unsaved layout is saved first, and the
  address follows). Clicking **Overview** opens the Overview page;
  clicking it there does nothing, because a view is how one leaves the
  page.
- The canvas, the element tree, the legend, the bars of the guided
  views, the quick-add box, the warnings and the Overview page all start
  to the right of the panel (`--nav`, 212 px). The panel is not shown on
  the project list or the lock screen.
- **On a phone** (760 px and narrower) the panel is closed and the ☰
  button at the left end of the header (`#navBtn`) slides it in over the
  page. Choosing an entry or pressing Escape closes it.
- **No view dropdown.** The header dropdown is gone; the panel is the
  one list of views.
- **Header order.** From the left: the project name, **Projects**,
  undo, redo, the save warning when a save failed, in Expert
  mode **Tree**, **+**, **Save**, **Revert**, **Display** and **More**,
  the warnings button when there are warnings, and **n not shown** when
  the model has statements no view shows. **Help**,
  **Chat** and **Expert** are on the right, after **Save version** and
  **Review** where those are on.

## Project overview (`viewer.html`, `overview.py`, `report_pptx.py`, specs 0048 and 0049)

A project opens on its **Overview** page: what the product is, how far
the work is, what needs attention, and where the other models of the
same product are.

- **Opening and leaving.** The page shows when the address names no
  view. A link with `?view=` opens that view, so a shared link, a reload
  and **Revert** keep their place. The name screen, the password screen and
  the project list keep that view (spec 0123). **Overview** at the top of the
  panel on the left (`#overviewBtn`, `aria-pressed`) opens it, and
  picking a view in that panel leaves it (spec 0050). While it is open
  the address has no `view`, so the address is a link to the
  overview, and Back and Forward move between the overview and the
  views. The page covers the canvas (`body.overview-open` hides the
  legend, the zoom bar, the edit bars, the tree and the detail sheet),
  and the plain keys of spec 0046 do nothing.
- **Views** are in the panel on the left, as on every page (spec
  0050). The one that was open last keeps a quiet mark.
- **The product**: a picture or logo, the project name, and a short
  description. Where the project has a
  system part def (spec 0063), the description is that def's doc:
  **Add a description** / **Edit description** writes `doc /* … */`
  into it in the project's package file (`Project.sysml` for a new
  project; one line, at most 400 characters, no
  `/*` or `*/`; empty removes it). Otherwise the description is stored
  in `overview.json`. The picture is 258 × 192 px. While the project
  can be edited, an empty picture place shows a **+**; clicking it (or
  the picture, to change it) opens a popup to drop a picture or
  **Browse your computer…** with the system's own file dialog (spec
  0056). A picture file dragged from the computer
  onto the product card is kept under `pictures/` in the project and
  becomes the picture (spec 0051; at most 5 MB, the type read from the
  file's content). With no picture a read-only project shows its
  initials. An SVG file is refused (opened on its own address it can run
  script).
- **Status counts** are taken from the model on every read with the
  groups of the Traceability view: stakeholders with a need, needs with
  a requirement derived from them, requirements satisfied by an element,
  and requirements verified. The page has no tiles for them (spec 0103):
  it lists each gap, and the model warnings, under **Needs attention**,
  and the counts that moved under **What changed**.
- **Order** (spec 0106): the product, method progress, **Needs
  attention**, **What changed**, **Connected models**.
- **Connected models** is shown once a model is connected. Before that the
  page ends with two small buttons (`#ovConnFoot`): **+ Add connected
  model** where the project can be edited, and **Open in VS Code** where
  the folder is on this machine. The section has one card per discipline-specific model of the
  product (code, CAD, electronics, simulation), with its name, tool,
  discipline, and a link that opens it in its tool. **Add connected
  model**, **Edit** and **Remove** change what a person typed. The
  synchronization line is never typed. It is what a connector last
  reported: *Not synchronized yet*; *Connected via MCP* with the time of
  the last synchronization and the number of artifacts exchanged; or
  *Model changed since the last synchronization* when the model text is
  newer than the report.
- **Model text** is a card the explorer works out itself when it serves
  a folder on the same machine: it opens the project folder in VS Code
  (`vscode://file/<folder>`) and reads *Same files*, because the editor
  and the explorer read the same `.sysml` files. Hosted mode has no such
  card.
- **Needs attention** lists each connected model that is behind, each
  gap in the trace ("1 of 5 needs has no requirement derived from
  them"), and the first six model warnings.
- **Links.** A link may be `http(s)://`, an application link
  (`vscode://`, `fusion360://`), or a file in the project folder (opened
  through `/api/doc`). `javascript:`, `data:`, `vbscript:`, `blob:` and
  `about:` links, a path that leaves the folder, and a drive path are
  refused by the server and again where the page builds the link.
- **Storage.** `<folder>/overview.json` (`version`, `image`, `summary`,
  `connections` with `id`, `name`, `tool`, `discipline`, `url`, and the
  reported `via`, `lastSync`, `artifacts`). A missing or broken file
  reads as empty; an entry that cannot be read is dropped. The counts
  are not stored.
- **For a connector.** `POST /api/overview` with
  `{"op": "sync", "id": "<card id>", "via": "MCP", "artifacts": 12}`
  records a synchronization at the server's time, or at `at` (ISO 8601).
  A tool that works on the files may write the same fields into
  `overview.json`. Nothing in the explorer talks to a CAD tool yet
  (FEAT-003).
- **Method progress** (specs 0049 and 0059): the guided activities in
  order, each Done, In progress (with the exit rules met), Next, or Not
  started, read from the state files under `process/`. Every row has a
  chat button: **Start in Chat**, **Continue in Chat** or **Review in
  Chat**. It opens the chat and sends "Let's start <activity>."
  (continue, review); while a reply is on its way, or the chat is not
  available, the sentence waits in the input box. The first core
  activity that is not done has the highlighted button
  (`ovContinueBtn`). The optional additions come under **Optional
  additions**, marked Optional until started, and are not counted in
  "N of 8 activities done". Two or more finished activities fold into that
  one line (`#ovMethodDone`, spec 0106); a click opens it, and it stays
  open while the page is open. The last row, **Just chat**, opens the chat
  with the cursor in the input box for anything outside the activities
  (`ovFreeChatBtn`); it sends nothing. An activity that fills a view
  opens it from its name. The section is absent where the assistant
  package is not installed.
- **What changed** (spec 0049): the elements added (`+`), changed (`~`)
  and removed (`−`) since a reference, twelve rows and then "and N
  more", with the counts that moved. "and N more" is a button that
  opens every row (`ovChangesToggle`); the list then ends with **Show
  fewer** (spec 0070). Each row has context in muted text (spec 0070):
  an added or removed element shows up to two phrases that place it
  (`need of Teacher`, `derived from QuickCleanup`, `satisfies Noise`,
  `part of CleaningMechanism`, `has part dustBin`, ...); a changed one
  shows the links it gained and lost (`now has part vacuumMotor`, `no
  longer satisfies Noise`), or `details edited` when no link moved.
  An element with a short id (`REQ-1`) is matched by that id, so a
  rename that keeps the id is one changed row (spec 0099). Under the
  row, the list names the old and new name, the old and new text, and
  each attribute that was added, removed, or edited (`verification
  method removed (test)`). An element with no short id is still matched
  by its qualified name. A snapshot entry is `[name, kind, hash, facts,
  fields]`; `fields` holds the text, the attributes, and the qualified
  name. A baseline from before has no facts, or no fields, and still
  loads: a changed element then shows where it sits now, or `details
  edited`, and an element that was not renamed still lines up with the
  qualified name. The progress report prints the same detail lines.
  An element is changed when its parsed content changed or a link that
  leaves it was added or removed. The name on a row is the same words
  as on the diagram (spec 0100).
  The reference is picked in a list. **Since my last visit** is kept by
  the browser (`localStorage`). A workspace project that records people,
  opened in a browser that knows the person's name (`sx-person-name`),
  keeps that person's snapshot at `sx-seen:<project id>:<name>`. An
  example, a single-model folder, or a browser with no name keeps one
  snapshot for the browser at `sx-seen:<project id>` (spec 0102). The
  snapshot does not follow a person to another computer. A visit ends
  after 30 minutes away, a reload keeps the list, the reader's own edits
  count, and a first visit for that key has nothing to compare with.
  **Since <baseline>** compares with a baseline.
  **One sentence** (`#ovChangeBrief`, spec 0102) sits above the list and
  describes the same comparison: "Since you last opened the project on
  10 Dec, 2 requirements were added and REQ-3's verification changed;
  Cleaning mechanism gained a connection to Frame." A baseline starts
  "Since the baseline Kickoff on 10 Dec". The day is UTC. The sentence
  names how many were added or removed (at most two kinds, then "N other
  elements"), one field change (verification, then the success
  criterion, the text, or a rename; a short id stays `REQ-3`), and one
  new connection. Names follow the open mode (spec 0100). Nothing
  changed: "Nothing has changed since you last opened the project on
  10 Dec." A first visit hides the sentence. The assistant is not asked
  to rephrase it. A person who does not hold the edit lease still sees
  it: `GET /api/overview` is not refused, and while the view-only banner
  is up the Overview starts below that banner.
- **Baselines** (spec 0049): **Set a baseline** asks for a name (a
  meeting, a review). The field starts as `Meeting YYYY-MM-DD HH:MM`
  in UTC (spec 0125). It writes
  `<folder>/baselines/<date>-<time>-<name>.json` with the status counts
  and a fingerprint of every element. Everyone who opens the project
  sees them. A project keeps at most 60. The page does not delete one;
  removing the file does. In the local explorer, when the workspace is in a
  git repository, setting a baseline also commits the project's folder,
  and only it, as `Set baseline <name>` with your git identity, and
  pushes the branch (spec 0085); the toast says whether the commit and
  the push went through. A failed push keeps the commit. On the hosted
  site the baseline is committed and pushed by the server (spec 0082),
  and **Save version** in the header opens the same dialog from any page
  (spec 0127).
  A baseline also starts the official SysML v2 check (see **Validation**).
- **History of a connected model** (spec 0049): every report is kept,
  newest first, and a card shows **History · N reports**: a
  seven-character id, the message (`message` in the report, or
  "Synchronized"), and how, how many artifacts, and when. The newest 50
  are kept. The card's state is what the newest report said.
- **Progress report (PowerPoint)** (spec 0049). The link is hidden for now
  (spec 0103, `SHOW_PROGRESS_REPORT` in `viewer.html`);
  `GET /api/overview/report.pptx` still answers. It downloads a six-slide
  deck (title, the trace now and at the baseline, what changed, method
  progress, the connected models with their reports in the period, what
  needs attention) against the baseline picked in the list, or the
  newest. With no baseline it is a **Status report** without a
  comparison. The file is built on request with the standard library;
  the explorer still has no dependency.
- **Not offered yet**: test results, deleting a baseline from the page,
  a company template for the deck, and the other ideas listed in
  ROADMAP.md under FEAT-009.

## Opening a model (`viewer.html`)

A project opens on its Overview page (above) unless the link names a
view. The views panel on the left lists every View and
switches to the one you pick (spec 0050). It stays
available in both modes. The address is
`/?project=<id>&view=<view-id>` for what is open, so copying it from the
browser is how a view is shared (spec 0103). The address gains
`?project=<id>` as soon as the open project's id is known: while the
model is still loading, after a parse error, and right after **New
project**, before the page reloads that project (spec 0100). A `view`
the link already names stays. Changing the project or
the view updates that query without reloading; Back and Forward follow
it. **Save** drops a leftover `home` flag from older
layout files; that overlay is gone. A View's optional `description` in
`views/<id>.json` is still kept through **Save** (there is no card that
shows it).

## Views (`viewer.html`)

A **View** is a curated, named presentation of model content — SysML v2's
own term for this (`view def`/`viewpoint def`). Unlike the block definition
diagram's element list (which is just "everything the parser found"), a
View's membership is set by the method activity that makes it (the
stakeholder view shows every stakeholder, and so on). The explorer does
not let you drop a member from a View, and the element tree is read-only
(spec 0036).

- The views panel on the left switches between Views. It lists them in the
  order the guided activities make them (Stakeholders, Context, the
  use-case activity views, System requirements, Decomposition,
  Interconnections), then the team's own Views in the order they were
  created; not alphabetically (spec 0030). In Expert mode the
  header has **+**
  (asks for a name in a dialog, creates it empty, and switches to it).
  **Rename** / **Delete** live under **More ▾** (confirmation on delete;
  if it was the last View, a Traceability View is created so there's
  always something to look at). New and Rename refuse a name another
  view already has, ignoring case and surrounding spaces (spec 0041).
- A brand-new folder (no `views/` yet) gets one **Traceability** View
  (`views/traceability.json`, `"kind": "traceability"`) on first launch,
  and so does deleting the last View (spec 0040). There is no Default
  View any more. Every View you create by hand starts empty (and shows
  the empty-view hint until you add members).
- **Traceability view.** The explorer, not the team, keeps its members:
  each time it is read (the view, the view list's count)
  they are worked out from the current model, in five columns from left
  to right:
  1. **Stakeholders**: what a need names with `stakeholder`, and every
     concrete part or actor def that specializes `Stakeholder` (the
     abstract categories are left out). A stakeholder that specializes
     `InternalStakeholder` is left out, and so is a need that only
     internal stakeholders state, even when the saved view still lists
     them (spec 0058);
  2. **Stakeholder needs**: requirements that name a stakeholder or sit
     in a package whose name contains "Need";
  3. **Requirements**: every other requirement;
  4. **Elements**: whatever `satisfy`s a requirement. The logical
     components (the part defs of the `Architecture` package) are left
     out unless one satisfies a requirement, even when the saved view
     still lists them (spec 0062). Decompose the system writes a
     `satisfy` for every requirement a subsystem or component covers,
     so those are traced (spec 0088). A note on the view names the parts
     of the architecture that satisfy no requirement (spec 0123);
  5. **Verification**: verification defs and cases, and whatever
     `verify`s a requirement.
  Requirement defs that only type other requirements (`StakeholderNeed`,
  `SystemRequirement`) and usage nodes are left out. Needs follow the
  stakeholder they name and requirements the need they derive from, so a
  trace reads across. Saved positions stay; a new member goes to the
  bottom of its column; a member that left the model leaves the View. When the model reloads (an activity apply, a model edit), an
  open Traceability View picks up new members without a page reload.
  The lines are the model's own `stakeholder`, `derive`, `satisfy`, and
  `verify` relations. It is listed after the activities' Views.
- **Requirements view as a table** (spec 0087). A view whose name or id
  says "requirement" (and is not a traceability view), such as
  **System requirements**, opens as a table instead of a diagram; the
  views panel labels it **Table**. There is no title above it. The rows
  are grouped by stakeholder need: a header row with the need's id,
  name, the number of requirements under it, its text and who states
  it, then the requirements derived from it (also through a chain of
  derivations) with id, name and text, sorted by id. A need with nothing
  derived from it says so. When that need was deferred, the row says
  `Deferred:` and the reason (spec 0098) instead of the empty-need
  line. Members that trace to no need come last
  under "Not derived from a need". **Satisfied by** and **Verified by**
  columns appear only when some row has one. A click on a need row folds
  or unfolds its requirements; **Needs only** in the table header folds
  every need, and then reads **Show requirements**. Folding is not saved;
  a requirement picked in the tree or a search unfolds its need. A click
  on a row selects and marks it. The table opens no detail card. The
  view file keeps its members and positions. The System requirements view
  stays a table when it is renamed.
- **Review** (spec 0122, REQ-VIEW-068). Below the table of the System
  requirements view, when the model has a review of the requirements: the
  analysis, each resolved issue with its resolution and the requirements
  it is about, and each stakeholder with whether they agreed, the date and
  their notes. Without any of the three there is no section. Another
  requirements view of the team does not have it, because the review is
  about the whole set. Open issues are not in the model and not on the
  page.
- **Life cycle view** (spec 0122, REQ-VIEW-067). A view of the kind
  `life-cycle` is a read-only page, labelled **Table** in the views panel.
  It shows the operational concept, the four life cycle stages with their
  scenarios or the reason a stage is not relevant, what each person must
  know and what is easy to get wrong, and the constraints on the solution
  with their source, or why there are none. A part that is missing says
  so, for example "Not considered yet." A stage the method does not know
  comes after the four. The page has no detail card. Everything on it comes
  from the `.sysml` files. It is listed after the activity views.
- An edge between two elements renders automatically once both are
  members. The activity that writes a View decides its members: the
  page has no **Show related** and no **Remove from view** (spec 0076).
- **Right-click context menu** (designed to grow — new entries are added in
  `nodeMenuItems()` in `viewer.html`):
  - on an *element*: **Rename…** and **Change description…** (below),
    the documentation link entries. Activity diagrams
    are Views (see below), not a submenu.
  - on a *connection*: **Delete connection** where the connection can be
    edited; otherwise no menu. **Hide connection** was removed (spec 0090).
  - on the *background*: **Unhide connections (n)** (for a View saved with
    hidden lines), **Fit view**.
  - on an activity *lane header*: **Remove stakeholder** (below).
  - close with Esc or by clicking elsewhere.
- **Rename and describe** (spec 0076): right-click an element on a block
  View → **Rename…** opens a dialog with its name, **Change
  description…** one with its description. They are shown while the
  project can be edited, and do what the detail sheet's **Edit** does
  (spec 0072) for that one field: the change goes into the SysML text,
  the activity that reads it runs again, renamed ids move in every view,
  and Undo puts the files back. An element the server will not edit gets its reason as a
  message. A step on an activity diagram is renamed where it is drawn,
  as before.
- **Documentation links**: right-click an element → **Add documentation
  link…** opens a dialog to enter a file path (e.g. a PDF; relative paths
  resolve from the model folder) or an http(s) URL. **Browse folder…** in
  that dialog opens a folder-tree browser rooted at the model's working
  folder (served by `GET /api/browse?path=`, which refuses to list anything
  outside that folder); clicking through folders and then a file fills the
  path field with the picked file's path relative to the working folder.
  Linked elements show a 📄 marker, and the menu gains **Open documentation
  (file.pdf)**, which opens the file in a new browser tab (local files are
  served via `/api/doc`). Links are global (not per-View) and stored in the
  layout file (`docs`) — remember to **Save**. Enter an empty value in
  **Edit documentation link…** to remove a link.
- **Documentation from a cloud drive** (spec 0064): the same dialog first
  offers **Google Drive**, **SharePoint / OneDrive** and **Dropbox**.
  Clicking one opens that drive's web page in a new tab (the user signs in
  there with their own account; the explorer never sees credentials and
  needs no app registration) and shows numbered steps: sign in, find the
  file, **Share → Copy link**, paste it into the field. A hint under the
  field names what was pasted (e.g. "✓ Google Drive link", "✓ Web link",
  or a file path). The link is stored as a plain https URL. For a drive
  link the menu and the detail sheet read **Open documentation (Google
  Drive)** etc. instead of the URL's last segment. Implemented by
  `DOC_CLOUDS`, `docCloudOf()`, `docLinkLabel()` and `docLinkHint()` in
  `viewer.html`.
- Each View's membership, positions, hidden connections, pan/zoom,
  display options, and optional `description` are
  saved in its own file (`<folder>/views/<id>.json`) with `"version": 1`
  — see Server below. The id is a filesystem-safe
  slug derived from the name when the View is created and never changes,
  even if you rename it afterwards.

## Element tree (`viewer.html`)

- A left-side panel lists every element in the *model* (not just the active
  View), grouped into a collapsible tree by `packagePath` (click a package
  header to expand/collapse its branch). It is **read-only** (spec 0036):
  it shows what is in the View but cannot change it.
  Toggle the panel itself with the **Tree** toolbar button; its open/
  closed state is saved in the layout file (`treeOpen`, default open).
- **Search** box at the top of the panel filters by name, short name, or
  qualified id (case-insensitive). **Kind chips** (All / Req / Part / Actor /
  Use case) further narrow the list. While a filter is active, matching
  packages stay expanded.
- Each element row has a disabled checkbox showing whether it's a
  **member of the active View** (and thus on the canvas right now).
  Ticking it does nothing; the method activity that owns the View decides
  its members.
- Rows for elements not currently in the View are dimmed, with a tooltip.
- **Package headers get a disabled checkbox too**, covering the whole
  package (including nested subpackages): checked when every element
  under it is a View member, unchecked when none are, and indeterminate
  (a dash) when it's a mix. Clicking the header expands/collapses the
  branch.
- Clicking an element's name selects it (same highlight
  as clicking it on the canvas) and, if it's a View member, centers the view
  on it — a quick way to locate an element without hunting across a large
  diagram.
- Each row gets a small color dot matching its kind (yellow = requirement,
  purple = actor, green = use case, blue = non-part usages; `part` /
  `part def` and other def-level elements are uncolored). A single
  part usage that only repeats its part def is omitted from the tree (the
  def stands in for it).
- Disabled (greyed out, non-interactive) while an activity View is
  active, since View membership only applies to the block definition
  diagram.

## Stakeholders view editing (`viewer.html`, `stakeholder_edit.py`, REQ-ACTV-017)

In both modes, the view whose id is `stakeholders` shows the edit bar at
the top centre (specs 0037 and 0057). Every edit changes
`stakeholders.sysml` and `stakeholder_needs.sysml` in place through
`stakeholder_analysis.py` (Identify stakeholders, and Define stakeholder
needs when it has started or the edit is about needs). Text written by
hand stays (spec 0113).

- **Add stakeholder** — name, optional description, category, and
  relation (both from the methodology, or not set). It goes under the
  other stakeholders.
- **Add need** — who states it (the selected stakeholder by default), the
  need as a sentence, and an optional short name (made from the words
  after "needs" when left empty). The id is the next free `NEED-<n>`. It
  goes beside its stakeholder.
- **Connect** — select a stakeholder or a need, press Connect, click the
  other end. The need gets one more `stakeholder` line.
  Escape cancels.
- **Delete connection** — select a stakeholder line and press the button,
  or right-click the line. A line to the stakeholder the need is listed
  under moves the need to the next one; the last line of a need is
  refused, since a need is always stated by someone.

Undo puts the SysML and the state files back. If the change is refused or
the model gets a new parser warning, nothing changes and the bar shows
why. A project whose stakeholders were written by hand without the
definitions of the activity (`Stakeholder`, `StakeholderNeed`) is not
edited; the bar says so. A project that still has registers is converted
by the first edit, or refused when the two disagree (see **The model is
the only record**). Deleting a stakeholder or a need is done through the
chat or in the SysML text.

## Use cases and actors (`viewer.html`)

- Actors (`actor def`) and use cases (`use case def`) render as ordinary
  block-definition nodes — actors tinted pale purple, use cases pale green
  — and can be added to any View like any other element, including
  `satisfy` edges from a use case to the requirements it addresses, and
  **association** edges to whichever actors/subjects are nested in the use
  case (see association under Parsing above) — add both ends to a View to
  see it.
- The legend gains an **association (actor/subject ↔ use case)** row
  whenever association edges are visible.
- There is no separate use case diagram mode: a View containing the use
  cases and their participants *is* the use case diagram. Define
  operational scenarios writes one, **Use cases** (spec 0111).
- A stakeholder connected to a use case and a swimlane of its activity are
  the same `actor` line in the file. Connecting someone gives them a lane,
  and removing the lane disconnects them.

## Activity diagrams (`viewer.html`, REQ-ACT)

- Opening a use case (double-click, the 🎬 marker, or **Open activity**
  on the node menu) shows its process. A `perform action` block still
  opens the same kind of View. The View is listed next to the others in
  the views panel.
- Each activity View file has `"kind": "activity"` and `"activityOwner"`
  (the owning def's id, or `<owner>::sub::<step>` for a sub-activity).
  Positions and pan/zoom are stored on that View like any other. If none
  exists yet, the explorer creates one named **Activity — &lt;owner&gt;**
  on startup, including for a use case that has no steps yet. The Views
  list leaves the prefix out, because the row says **Activity**, and shows
  the name in words in Standard mode (`navViewName`, spec 0106).
- The canvas is a swimlane diagram. Each stakeholder is a **vertical
  column** labeled with their type (Nurse, not the role name `nurse`).
  Succession goes **downward** on orthogonal arrows. Steps are rounded
  rectangles. `start` is a filled circle and `done` is a bullseye, both
  centered across the lanes. `decide` is a white diamond and `merge` a
  smaller grey diamond; the guard is the label on the yes arrow and
  `else` is labeled `no`. `fork` and `join` are black bars spanning the
  lanes they touch. The start, the end and each bar have a row of their
  own, so no step covers them (spec 0123). Item flows are not drawn (spec 0031). Layout is
  automatic: a new step takes the next free row in its lane, so the
  picture stays readable as it grows. Rows are 1.5 step heights apart
  and nodes are centred in their lane (spec 0055). No arrow crosses a
  step or runs along another arrow: an arrow that would pass through a
  step in its lane (the second outcome of a decision stacked under the
  first) goes round the side, a decision's on the right and an arrow
  into a merge on the left. Flow guards are always shown (not
  gated by the edge-labels Display toggle).
- The activity's edit bar sits at the top centre of the canvas (both
  modes, spec 0057): **Add stakeholder** (a new lane, chosen from the
  stakeholders and external systems in the model that have none yet;
  internal stakeholders are not listed, and **Someone new…** asks for a
  name and adds a `part def`, spec 0111), **New activity** (a new use
  case), and, with a step selected, **Connect** (then click the next
  step), **Decision**, **Fork**, **Rename** and **Delete**. Clicking an empty
  part of a lane and typing a name adds a step in that lane. A selected
  step is the one it follows; otherwise it follows the last step in the
  lane, or the current end of the flow. Right-click a step for **Make
  sub-activity**; opening that step shows its own start-to-end diagram.
  Every edit is `POST /api/activity` and is written into the `.sysml`
  file. The same edits are available to the embedded chat as the
  `edit_activity` tool, which can also take one arrow out
  (`disconnect`). If a person, a place in the flow, or one of a
  decision's outcomes is missing, the tool does not write and the chat
  asks. A successful edit reloads the model, shows the activity, and
  uses the same toolbar status as any other save (**Saving…**, then
  **Saved**, or **Error**). **Undo** restores the `.sysml` text from
  before that edit, including a direct edit (rename, lane move, reorder,
  or insert). The interview quick-add bar stays off this view, so
  **Add stakeholder**, **Add use case** and **Connect actor** are not a second copy of
  **Add stakeholder**, **New activity**, and **Connect**.
  The same edit twice changes nothing. A step that already has a next step
  gets a second one only through a decision or a fork, and a path back to an
  earlier step goes through a merge. **Connect** from a decision asks for the
  condition. Deleting a step joins the step before to the step after; a
  decision, merge, fork or join left with one path goes too. A step with no
  arrow stays on the diagram. Each edit records the status of Define
  operational scenarios again, so the Overview follows the diagram, and
  Undo puts the status back (spec 0123).
  Deleting the only step in a lane keeps the lane, as an actor with no
  step, in its place. A step in a lane for someone the model does not
  define adds one `part def` for them. A name in an activity edit loses
  any apostrophe, the way it is written to the file (`Surgeon's check`
  becomes `Surgeons check`), so later edits can refer to it as typed
  (spec 0041).
  Click (or right-click) a lane's header, the band with the
  stakeholder's name, for **Remove stakeholder**. A lane with no step is
  removed: its `actor` goes from the activity, and the stakeholder's
  `part def` stays in the model (`remove-lane`, one Undo step). A lane
  with a step is not removed; the activity bar shows the warning "Can
  remove a stakeholder only when no activity is assigned to it", and the
  server refuses the same op (spec 0090).
- The diagram itself can be edited without the bar
  (spec 0006). **Click an action** and type: Enter commits the rename,
  Esc cancels. The name is checked the same way as **Rename** (empty is
  ignored, a name already on the diagram is refused) and every reference
  in the text is updated. **Drag an action sideways** into another lane:
  a ghost follows the pointer and the lane highlights; on drop, that
  stakeholder's `perform` moves and the successions stay. **Drag it up
  or down**: an insertion line shows the arrow it will join, and the
  `first`/`then` chain is rewritten so the step is spliced out and
  inserted there. A step or an arrow inside a decision or a fork is
  refused ("That move would break the branch structure.") so the model
  is not corrupted. **Click a succession arrow** (a wide hit area, blue
  while hovered) and choose **Insert activity** (type a name; the step
  lands in the source step's lane) or **Insert decision** (a `decide`
  with Yes / No and a `merge` back to the original target, the same
  shape as the Decision tool). Each of these is one undo step and is
  committed in hosted mode through the same save as the activity bar.
- **The system is the subject** (spec 0118, REQ-ACT-012). A new use case,
  from **New activity**, **Add use case** or the chat, starts with
  `subject <system> : <System>;`, and the packages it needs are imported.
  The official parser accepts it with no edit by hand. The lane of the
  system is that subject: it is there before it has a step, is never an
  `actor`, and cannot be removed. The system is the one `project.json`
  names, else the part `system` or the one part of `SystemContext` that is
  not outside the system, else the same in `OperationalContext`, else the
  subject the requirements and use cases share. When none of these says it,
  nothing is written: the page asks **Which element is the system?** and
  sends the edit again with the answer, and the chat asks the team. An edit
  of an older use case with actors and no subject adds it; an actor that is
  the system becomes the subject with its steps. A use case nobody edits
  does not change. A sub-activity is an `action`, which may have no subject
  or actor, so its lanes are `ref part`.
- A use case and a new person get an UpperCamelCase name, whatever was
  typed. A guard of several words becomes one name: "battery low" is written
  `batteryLow`.
- A control node can still be nudged vertically until the next edit,
  which lays the diagram out again. Switch away with the views panel or
  Home, same as any other View; a saved session reopens it through
  `activeView` in `layout.json`.
- There is no `activity` keyword and no `perform … by`. The older
  `perform action` blocks are still read, with no warning, because the
  official parser accepts them (see Dialect notes). New edits write the
  newer form. An edit to an older block rewrites that block, keeps a
  `subject` or `ref part` lane as that keyword, and leaves the use case's
  other older blocks alone (spec 0102).

## Version

The package version lives only in `src/system_explorer/version.py`
(`__version__`); `pyproject.toml` reads it from there
(`dynamic = ["version"]`), so there is no second copy to keep in sync.
`system-explorer --version` prints it, `GET /api/model` reports it as
`explorerVersion`, and the page's **Help** popup shows it at the bottom
left, locally and on the hosted site. The server writes it into the
`<meta name="explorer-version">` tag of the page when it serves `/`
(spec 0126), so it is there before any project is open.

It follows [semantic versioning](https://semver.org/) (spec 0109,
REQ-CLI-005). [CHANGELOG.md](CHANGELOG.md) says what each version changed;
[docs/development.md](docs/development.md), *Versions*, says when to raise
which number and how to release. The `version` field in the saved JSON files
is a file-format number and is separate.

## Server (`src/system_explorer/app.py`)

- `GET /` — the viewer page, served verbatim
- `GET /api/model` — the folder is re-globbed for `.sysml` files and
  re-parsed on every request, so a file added, edited, or removed in the
  folder shows up on refresh/**Reload model** without restarting the server;
  the response includes the validation `warnings` array (see Validation)
  and `explorerVersion`. `lifeCycle` (`concept`, `stages`, `usability`,
  `constraints`, `noConstraints`) and `requirementsReview` (`analysis`,
  `issues`, `reviews`) are what the Life cycle view and the Review section
  show, read from the `.sysml` files (`team_records.py`, spec 0122); each
  is `null` when the model has nothing of it
- `GET /api/overview` — what the Overview page reads (spec 0048): the
  content of `overview.json`, the status counts worked out from the
  model, the model-file count and last change, each connected model's
  `behind` flag, and, when the folder is on this machine, `folder`
- `POST /api/overview` — one operation: `describe` (`summary`, `image`),
  `connect` (add or change a card), `disconnect`, `sync` (a connector's
  report, with an optional `message`), `baseline` (`name`). Each changes
  only its own fields. A refused operation is 400 with
  `{ok: false, error}` and writes nothing
- `GET /api/overview?since=<baseline id>` — the same answer with
  `changes` told against that baseline instead of the newest. Every
  answer also carries `snapshot`, `baselines`, and `method`
- `GET /api/overview/report.pptx?since=<baseline id>` — the progress
  report as a PowerPoint file, sent as a download
- `POST /api/overview` with `{op: "picture", name, data}` (`data` in
  base64) — keeps a dropped picture under `pictures/` and names it in
  `overview.json`; anything but a PNG, JPEG, GIF or WebP of at most 5 MB
  is refused with nothing written
- `GET /api/overview/image` — the picture named in `overview.json`, only
  when it is an image file inside the project folder
- `GET /api/layout` / `POST /api/layout` — global state persistence, always
  at `<folder>/layout.json`
- `GET /api/views` — list of `{id, name, description, elementCount, kind,
  activityOwner, order}` for every View (`<folder>/views/*.json`). `kind` is
  `"bdd"` unless the file says another, such as `"activity"`,
  `"traceability"` or `"life-cycle"`. `order` is the place of the
  guided activity that makes the View (an activity View and the Life cycle
  view take the scenarios activity's place; any other View ranks after all
  activities).
  The list is sorted by `order`, then by the View's `created` stamp, then
  by name (spec 0030).
- `GET /api/views/<id>` — one View's full content, plus `revision`, a
  fingerprint of the file (spec 0065; not stored in the file)
- `POST /api/views` — create a View; body `{"name": "..."}` (optional
  `kind`, `activityOwner`, `description`), response the same shape as a
  listing entry. The new file carries `created`, a UTC timestamp that
  keeps the View list in creation order. The id is a slug derived from the name (lowercased,
  non-alphanumerics collapsed to `-`; a colliding slug gets a `-2`,
  `-3`, … suffix) and is fixed for the View's lifetime. An activity view
  (`kind: activity`) of a use case that a view already shows is not
  created again: the response is that view's entry (spec 0079,
  REQ-VIEW-050)
- `PUT /api/views/<id>` — replace a View's content (also used for renames —
  the id/filename never changes, only the `name` field inside); an
  idempotent create-or-replace, not update-only. The answer carries the
  file's new `revision`. A body whose `revision` is not the file's (the
  page held a copy from before an activity regenerated the view, or
  another tab saved it) is merged, not written over the file: the
  file's elements stay, and the save keeps its positions, pan and zoom,
  options, hidden connections, name and description. The answer then
  has `merged: true` and the merged `view`, which the page draws (spec
  0065). A body without `revision` (a script) is written as sent.
- `DELETE /api/views/<id>` — remove a View
- `GET /api/stakeholders` — what the Stakeholders view may edit:
  `{editable, reason, stakeholders, needs, nextNeedId, categories,
  relations}` (spec 0037)
- `POST /api/stakeholders` — one Stakeholders-view edit
  (`src/system_explorer/stakeholder_edit.py`). Body `{"action": ...}`:
  `add_stakeholder` `{name, description?, category?, relation?}`,
  `add_need` `{stakeholder, text, name?, id?}`, `connect` `{a, b}` (a
  stakeholder and a need, by name, either order), `disconnect` `{need,
  stakeholder}`. Runs the stakeholder tool on the changed list, and
  answers like `/api/model/edit` (`files` carries before and after for
  Undo). In hosted mode the changed files are committed as the signed-in
  user.
- `POST /api/model/edit` — interview quick-add and undo of those writes
  (`src/system_explorer/model_edit.py`). Body `{"action": ...}`:
  - `add_stakeholder` — `{name, description?}`. Adds to the stakeholder
    list when the project has one, like `POST /api/stakeholders`
    (spec 0111). Otherwise writes a `part def` (not
    an `actor def`) into the existing `*Context.sysml` file, or a new
    `SystemContext.sysml`. A phrase such as "the nurse" is stored as
    `TheNurse`. An optional description becomes `doc /* … */`.
  - `add_use_case` — `{name, description?}`. Writes a `use case def` into
    the existing use-case file, or a new `UseCases.sysml`.
  - `link_actor` — `{useCaseId, stakeholderId}`. Inserts
    `actor <lowerCamel> : <Type>;` inside that use case, and a
    `private import Package::*;` when the stakeholder's package is a
    different one, so a conforming parser can see the type.
  - `restore_files` — `{files: [{name, text}]}`. Puts named `*.sysml`
    files in the model folder back to an earlier text (empty text deletes
    the file). Used by Undo. Refuses any name that is not a bare
    `*.sysml` filename, a `process/*.yaml` file (the state files an
    edit writes, spec 0037), a `views/*.json`
    file or `layout.json` (an element rename moves ids there, spec 0072;
    their text must be a JSON object). At most 80 files.
  - `edit_element` — `{id, name?, doc?}` (`element_edit.py`, spec 0072).
    Renames an element and/or sets its description in the `.sysml` text
    and runs the activities that read it. The answer adds `id` (the
    element's id now), `renamed` (`{oldId: newId}` for every id the
    rename moved in the views and the layout) and `reload` (the system
    was renamed, so the project was too).
- `GET /api/element?id=<id>` — what the detail sheet's Edit dialog
  starts from: `{editable, reason?, name, doc, source, system}`. `doc`
  is the field of the activity that the dialog changes (spec 0072).
  A write that would add parser warnings is rolled back. On success the
  same save path as a view save runs: the file is written locally, and in
  hosted mode it is committed and pushed as the signed-in user. The
  quick-add bar (**Add stakeholder**, **Add use case**, **Connect actor**;
  each opens a small form, spec 0106, and the last starts with the selected
  stakeholder or use case) is shown on a view whose name or id contains
  "use case", and hidden on context views, activity views, and everywhere
  else. New elements are added to the open view.
- `GET /api/doc?path=` — a linked documentation file. Locally it serves a
  file inside the open model folder, and a file outside it only when a
  documentation link in `layout.json` (`docs`) names that file. Any other
  path is 404, so the route does not read the rest of the disk
  (REQ-CLI-004). The hosted rule is under **Hosted mode**.

**Request checks (spec 0017, `request_guard.py`).** The local server has
no sign-in, so it checks two headers:

- A request whose `Host` is not `127.0.0.1`, `localhost`, or `::1` is
  answered 403. A DNS name pointed at the machine fails this.
- A `POST`, `PUT`, or `DELETE` with an `Origin` other than the address it
  was sent to is answered 403 and writes nothing. A page on another site
  cannot save into the model. A script sends no `Origin` and is accepted.
- `SYSTEM_EXPLORER_ALLOWED_HOSTS` lists extra host names, comma-separated,
  for a port forwarded from a remote workspace (REQ-CLI-003).

Every write route reads its body the same way (REQ-CLI-002). A body that
is not JSON is 400. `POST /api/layout`, `POST /api/views`, and
`PUT /api/views/<id>` also answer 400 for JSON that is not an object. A
body over 32 MB is 413 and is not read. The check runs before any write,
so a refused request does not copy a packaged example into a project.

## Projects (REQ-PROJ)

A workspace holds many models. Hosted mode is always a workspace.
Locally, `system-explorer <folder> --workspace` is one, and so is a folder
that has no `.sysml` files yet. `system-explorer <folder>` on a folder that
already has `.sysml` files still opens that folder as the one model.

- **Name.** The toolbar and the Projects menu show the `name` field in
  `project.json`. The folder id stays put, and the SysML packages are not
  rewritten: a new project stays `package Project`, because those names
  are imported across files and stored in views. See [specs/0005-project-naming.md](specs/0005-project-naming.md)
  and spec 0100.
  A name must not be empty or only whitespace, and it is at most 80
  characters.
- **The project is its system** (spec 0063). A new project's name is
  also a SysML part def: "Vaccum Cleaner" writes `part def VaccumCleaner`
  into `Project.sysml`, and `project.json` records `"system":
  "VaccumCleaner"`. (A name a package or an activity's own def already
  uses gets `System` after it: the default "New project" is
  `NewProjectSystem`.) The stakeholder, context and architecture
  activities reuse that part def and import its package. Renaming the
  project renames the part def everywhere in the project: identifiers in
  every `.sysml` file (the def, its usage `vaccumCleaner`, and
  `VaccumCleanerArchitecture`), the `system:` lines in `process/`, and the
  ids in the views and `layout.json`. Docs and comments are left as they
  are. A name the model already uses is refused. The page reloads after
  such a rename. The chat can do the same with its `edit_system` tool,
  which also renames the project. A copied example, or a project made
  before spec 0063, has no `system` and keeps the old behavior.
- **New project.** A package file `Project.sysml` (`package Project`) and
  an empty context file `ProjectContext.sysml` (`package ProjectContext`),
  plus `project.json` (spec 0100). The names do not follow the display
  name. The context activity writes `context.sysml` later, a different
  file. A project that already has `NewProject.sysml` keeps that file;
  nothing renames it. **Projects → New
  project** opens a small dialog (the suggestion is "New Project") and
  creates the project with the name you enter. The tool never creates a
  project on its own: not on sign-in, not for a request that has no
  project, and not when a local workspace starts (spec 0022, which
  replaces that part of spec 0004).
- **One project at a time.** The open project is the `sx_project` cookie
  of that browser. Signing in again opens the project the browser last
  had open. A local workspace opens its newest project. With no project
  open, the page shows **Open a project** in place of the diagram: the
  saved projects, **New project**, and the
  examples. Until one is picked, the model, every write, and the chat
  answer 409 (REQ-PROJ-008). An empty list says there is no project yet
  and offers **New project**.
- **Where they live.** `<workspace>/projects/<id>/`. `<id>` is a lowercase
  token. The decision to keep them in the git repo, and not on the
  container disk, is [docs/adr/0007-git-backed-projects.md](docs/adr/0007-git-backed-projects.md).
  On the hosted site, a **new** project is instead its own GitHub
  repository (spec 0095); projects already in `projects/` stay there.
  See **A repository per project** under Hosted mode.
- **Rename.** Click the project name, or choose **Projects → Rename**.
  The same dialog saves the new display name. The file names and the
  package names stay; a project that has a system part def still renames
  that part def (spec 0063). In hosted mode that write
  is committed with the other project saves. The page updates the toolbar
  and the menu without reloading, so undo steps for the open project stay.
  The packaged examples are read-only and cannot be renamed. Renaming a
  project that has its own repository changes the display name and keeps
  the project id and the repository name.
- **Open recent.** The **Projects** toolbar menu lists saved projects,
  newest first, by display name. Choosing one sets the `sx_project`
  cookie, clears the undo history, and reads that project in place (the
  address becomes `/?project=<id>&view=<view-id>`). Creating a project
  does the same. Undo steps belong to the project that was open. A link
  with `?project=<id>` selects that project when the id is one this
  request may read; an unknown id stays on the current project and the
  page shows a short notice. See [specs/0010-deep-links.md](specs/0010-deep-links.md).
- **Your name on a link** (spec 0080, REQ-PROJ-013). A page loaded from
  a link that names a saved project (`/?project=<id>`) asks **Who is
  working on this project?** before it shows the project. The field is
  filled with the name this browser gave last, or the hosted session's
  name; an empty name is refused. A tab asks once per project, and a
  project opened from the menu or just created does not ask. Examples,
  a single-model folder and a locked project do not ask.
  **Continue** posts `POST /api/projects/presence` with `{"name"}`; the
  server adds the name to `people` in `project.json` (`name`, `first`,
  `last`, newest first, at most 50; the same name, case ignored, gets a
  new `last`). In hosted mode that write is committed as
  `<name> opened the project`. `GET /api/projects` lists `people` with
  each saved project. The Projects menu and the project list show
  "Opened by <name> · <date time>" under the project. The name is not a
  sign-in, and an example records nothing
  (`{"recorded": false}`).
- **The workspace root is not a project.** `.sysml` files that sit in
  the workspace root are not listed. `system-explorer <folder>` still
  opens a single model when that folder itself contains `.sysml` and
  `--workspace` is not set.
- **Examples.** No example model ships with the package (spec 0105), so
  the **Projects** menu and the project list show no **Examples** heading.
  The mechanism is kept: an example listed in `projects.bundled_examples()`
  is read-only, is listed after the saved projects under that heading, and
  in a workspace the first save or other write copies it to a new project
  and continues there. The response includes `switchedProject` with the new
  id, and the page reads the copy in place with an empty undo history.
- **One toolbar.** From the left: the project name (a button;
  click it to rename), **Projects**, **Undo**, **Redo**,
  and the save warning when a save failed; Review (when on, spec 0081),
  Help, Chat and Expert are on the right. **Save** is
  an Expert-mode control.
- **The Projects menu stays in the window.** It opens under its button,
  to the right. Each time it opens it is placed so that all of it is
  inside the window (8 pixels from every edge), it is no wider than the
  window, and it scrolls when the list is longer than the room below the
  header. An open header menu is drawn above the notices, the bars, the
  views panel and the chat. See [specs/0053-examples-in-the-projects-menu.md](specs/0053-examples-in-the-projects-menu.md).
- **Routes.** `GET /api/projects` returns `{current, projects, examples, canCreate}`.
  `POST /api/projects` creates an empty project. The body may be
  `{"name": "..."}`; omit `name` for "New project". A blank, whitespace-only,
  or over-long name is a 400 and creates nothing. `POST /api/projects/rename`
  with `{"name"}` renames the open project (403 when that project is
  read-only). `POST /api/projects/open` with `{"id"}` switches.
  `POST /api/projects/example` with `{"id"}` opens a listed example, and
  is a 404 when there is none. The ids `example` and `infusion` are
  reserved. Neither is a directory name under `projects/`.
- **Project passwords** (REQ-HOST-004, REQ-HOST-007). In hosted mode a
  project is locked by `PROJECT_PASSWORD_<ID>`, where `<ID>` is the
  project id in uppercase and hyphens are underscores (`ward-cooling`
  reads `PROJECT_PASSWORD_WARD_COOLING`). Unset or blank means the
  project is not locked. The value is never committed. Opening a locked
  project from the menu shows a password
  prompt and a lock icon. The model, its views, its layout,
  documentation, and the browse listing are not returned, and writes
  are refused, until the password matches. The check hashes both sides
  and compares the digests. A success is stored as
  `unlocked: {"<id>": true}` on the signed session cookie. Unlocking
  one project does not unlock another. The password is not stored.
  After a match, saves are committed like any other save. Local
  `system-explorer` does not ask. Anonymous hosted mode has no session
  cookie, so it cannot unlock a locked project.   `POST /api/projects/unlock`
  with `{"password": "..."}` checks the project that is open; a project
  id in the body is ignored. A link `?project=<id>` does not bind a
  locked project and does not return its files unless that session is
  already unlocked (REQ-PROJ-007).
- **One editor at a time** (spec 0101, REQ-HOST-023..025). On a hosted
  project with a signed-in person, the first one to open it holds an
  edit lease in the memory of this process. The page heartbeats about
  every 12 seconds. `LEASE_TTL_SECONDS` (default 60) is how long a
  quiet browser may go without a heartbeat. `LEASE_IDLE_SECONDS`
  (default 900) is how long the holder may go without changing the
  model. Leaving the page releases the lease. Someone else sees
  `Name is editing — view only`, with editing controls and the chat
  composer disabled, and **Start editing** once the lease is free.
  **Take over** asks, then takes the lease; the previous editor's next
  heartbeat switches them to view only. A save, a layout or view write,
  a model edit, a rename, a baseline, Save version, and a chat turn are
  refused with 409 when the caller does not hold the lease. A save that
  names an older model revision is refused with 409, so a stale tab
  cannot overwrite. `project.json` is not part of that revision, so
  recording who opened the project does not make a save look stale.
  The password is checked first. Local `system-explorer`, and a hosted
  server with no signed-in user, do not show the banner. The lease is
  not shared with a second instance and is dropped on restart. A
  background tab whose timers are frozen can lose the lease after
  `LEASE_TTL_SECONDS`.
- **No project at startup** (REQ-HOST-008). Hosted startup creates
  nothing. An empty workspace shows the project list and **New project**.
  A folder already under `projects/` is left as it is. Local mode does
  not create one either.

A state machine is read from a use case: an untyped `use case Name { }` is a
use case, nested `state` blocks become state nodes, `entry action` lines
show as attributes, and `transition … accept … then …` is a transition edge
labeled with the event. An initial `transition Actions::Action::start then X`
is not drawn (REQ-PARSE-014). A self-transition is drawn as a loop
(REQ-PARSE-010). Also left out of the diagram, with no warning: `assert` /
`assume` / `require` constraint bodies, `public import` of a library, and a
trailing `view 'Name'`. A part-based `perform` other than the swimlane
spelling is not parsed (REQ-PARSE-016).

## Expert review form (`viewer.html`, `review.py`, spec 0081, REQ-VIEW-051)

The reviewers of the thesis's expert review (Chapter 7; the instruction is
Appendix B) answer six questions in the tool and send the answers by
e-mail.

- **On or off.** The form is on when the server has a review address:
  `REVIEW_EMAIL` (hosted and local) or `--review-email` (local), else
  `DEFAULT_ADDRESS` in `review.py`, so it is on by default. `off` (or `0`,
  `none`) turns it off. An address without `@` or with white space is
  ignored with a warning.
- **No mail service.** The server sends no e-mail and needs no mail
  account: the reviewer's own e-mail program sends the message.
  Then the toolbar shows **Review**, before **Chat**.
- **The form.** The six questions of Appendix B, each with *yes*, *in
  part* and *no* and a field for the reason, tall enough for one or two
  sentences; **About you** (role,
  industry, years of experience in product development, experience with
  systems engineering: none, have used it, have introduced it); and
  **Other remarks**. The text is in `review.py`; keep it identical to the
  thesis. Question 6 is open in the thesis (alternative A or B); the form
  shows alternative A. The introduction says there are six questions,
  and the dialog title shows `N of 6 answered` so a short window still
  says how many there are (spec 0100). What the reviewer types is kept
  in the browser as it is typed (`localStorage`). The key is
  `sx-review-draft:<project id>`, and, when the project records people
  and this browser has a name, `sx-review-draft:<project id>:<name>`
  (spec 0125). A draft from another project is not shown. The older
  unscoped key is not read.
- **Send by e-mail** opens a `mailto:` link: the reviewer's e-mail
  program opens a message to the review address, subject `Expert review:
  <project>`, with the project name and link, the name given on the link
  (spec 0080), each question with its answer and reason, About you and
  Other remarks. The reviewer sends it. **Copy answers** puts the same
  text on the clipboard, for a browser with no e-mail program set up.
- **Progress over several days** (spec 0084, spec 0125). A status line
  under the questions says *Saved in this browser at HH:MM. N of 6
  questions answered.* and changes with every edit. **Save progress**
  saves and says so in the dialog; it leaves the form open. **Send by
  e-mail** and **Copy answers** do nothing until at least one question
  is answered, and the dialog says so. With some questions still open,
  the subject ends with `(progress: N of 6 answered)` and the body
  starts with *Progress: N of 6 questions answered. More answers will
  follow.*, and the answers stay in the form for the next sitting.
  Those messages, and a warning, sit in the dialog footer above the
  buttons. The answers are kept in this browser only; another browser
  or device does not see them.
- **Routes.** `GET /api/review` returns `{enabled, to, intro, answers,
  questions, about}`. `POST /api/review/mail` with `{answers, project,
  link, reviewer}` returns `{to, subject, body, mailto, answered, total}` (404 when no
  address is set). Each field is cut to 2000 characters. The server
  sends nothing and stores nothing: the answers are not committed, since
  a hosted model repository may be public.

## Hosted mode (`src/system_explorer/cloud.py`, REQ-HOST)

`system-explorer-cloud` serves a workspace from a GitHub repo to a whole
team from a container (`Dockerfile` and `render.yaml`, a ready-made Render
blueprint, are at the root of this repo; the models live in that repo, under
`projects/`). The blueprint serves this repository itself (spec 0082): the
container clones it and opens its `projects/`, so a project committed here
is on the hosted site, and hosted changes are committed back here. Step-by-step setup is in
[docs/hosting.md](docs/hosting.md). The git repo stays the single source of
truth — the container holds only a disposable clone:

- **Startup** — clones `GITHUB_BRANCH` of `GITHUB_REPO` into `WORK_DIR`.
  `MODEL_PATH` is the workspace inside the clone (it may not escape the
  repo, and it must be a directory). It does not have to contain `.sysml`
  files. Signing in creates nothing. It opens the project that browser
  last had open, or shows the project list. Projects live under
  `projects/`. Startup creates no project. When `PROJECT_PASSWORD_<ID>`
  is set, that project stays locked until its password is entered. See
  **Projects**.
- **Reads pull** — every signed-in GET first runs `git pull --rebase`, at
  most once per `PULL_INTERVAL` seconds (default 30), so `.sysml` edits and
  Views pushed from teammates' IDEs show up on refresh. A failed pull is
  aborted and logged, and the server keeps serving what it has.
- **Writes commit and push** — creating, saving, renaming, or deleting a
  View and saving `layout.json` each make one commit, authored as the
  signed-in GitHub user (via their `<id>+<login>@users.noreply.github.com`
  address, so GitHub links it to their account), or as
  `<name> (guest) <guest@system-explorer.invalid>` for a guest (the
  reserved `.invalid` domain links it to no account), with messages like
  `Update view 'Context'`. Those commits are not signed with the machine's
  git signing key, and fsmonitor is left off, so a developer gitconfig
  cannot block a save. A save that changes nothing makes no commit.
  Pushes run in the background, so a burst of saves goes out as one push about
  1 s after the last save. A pan, zoom, or fit is not one of those saves on
  its own: the camera stays in the browser and is committed with the next
  diagram edit, on leave, or at most once per 30 seconds (REQ-VIEW-014).
  When the process stops (Render sends SIGTERM on
  restart), a push that is still waiting runs immediately, and a push that
  has already started is waited on, so the commit is not left only on the
  container disk (REQ-HOST-009).   A push rejected because someone else pushed first is retried
  once after a rebase. On a hosted project, one person edits at a time
  (spec 0101): everyone else sees the project read-only, and a save from
  an older copy of the model is refused. A project opened on one machine,
  with no signed-in team, still saves as before.
- **Deferred commits** (spec 0082, spec 0127, REQ-HOST-015..017,
  REQ-HOST-027, REQ-HOST-028) — with
  `AUTOSAVE_MINUTES` above 0 (the Render blueprint sets 5), a save is
  written in the container and recorded as pending instead of committed.
  A project is autosaved once its oldest pending save is
  `AUTOSAVE_MINUTES` old, and not before: the pending files are
  committed as the bot in an `Autosave: N change(s)` commit, whose body
  lists the saves and who made them, and pushed. A project whose changes
  are newer waits for its own five minutes. **Set baseline** commits the
  project's pending files with the baseline at once, as the person.
  **Save version** in the toolbar (hosted, deferred only) opens the same
  dialog as **Set a baseline**, with the suggested name
  `Meeting YYYY-MM-DD HH:MM`, and sets that baseline from any page. When
  a project has had changes without a baseline for `REMIND_MINUTES`
  (default 5), the page opens that dialog with a reminder; Cancel asks
  again after another `REMIND_MINUTES`. The button shows a dot while
  such changes exist. Shutdown autosaves every pending file before it
  pushes. `GET /api/save-status` backs the button.
  `POST /api/save-version {"message"}` still commits the open project
  with a message, for a script; the page does not call it. Without
  `AUTOSAVE_MINUTES`, every save is committed as above.
- **Sign-in** — every page and API request needs a session; signed out, `/`
  redirects to `/auth/login` and the API returns 401. `/auth/login` asks
  for a name and offers **Continue as guest**, with a **Sign in with
  GitHub** link (`/auth/github`, GitHub OAuth) beside it. With
  `GUEST_SIGN_IN=0` it goes straight to GitHub. A
  link `/?project=<id>&view=<id>` is opened again after sign-in; any other
  path or parameter is dropped. Only
  collaborators on `GITHUB_REPO` get in, unless `ALLOWED_USERS` (a comma-separated
  list of GitHub logins, case-insensitive) is set, in which case only those
  users can sign in. The session is a stateless HMAC-signed cookie (`HttpOnly`,
  `SameSite=Lax`, `Secure` when `PUBLIC_URL` is https) that lasts 7 days;
  rotating `SESSION_SECRET` signs everyone out. `/auth/logout` signs out,
  and `/auth/me` returns `{login, name}`, plus `guest: true` for a guest. The
  local tool answers it with both empty.
- **Guests** (spec 0054, REQ-HOST-014) — on by default. A guest types a
  name; control characters, `<`, `>` and `"` are dropped and it is cut to
  60 characters, and an empty name is refused. The session holds the name
  and the login `guest:<name-with-hyphens>` (a `:` never occurs in a
  GitHub login). The name is kept in a cookie for a year to fill in the
  form next time, and the server log records each guest sign-in. A guest
  may do what a collaborator may: edit, save, and use the assistant. A
  project password still applies. A sign-in form posted from another
  origin is refused with 403. A guest is not verified: anyone with the
  URL can sign in under any name, so set `GUEST_SIGN_IN=0` where only
  collaborators may edit.
- **`/healthz`** — public, `{"ok": true}`, for the platform's health check.
- **Documentation links** — `/api/doc` serves only files inside the clone,
  never absolute paths or `../` escapes onto the server's filesystem. A
  link may point at a file elsewhere in the clone. A file inside a
  password-locked project is refused until this session has entered that
  project's password, whichever project is open, and `/api/browse` does
  not open that project's folder. `.git` is never served or listed
  (REQ-HOST-010, spec 0017).
- **Token hygiene** — `GITHUB_TOKEN` goes into each git command as an HTTP
  header, so it never ends up in `.git/config`, the remote URL, or error output.
  It is also removed from any GitHub error the page shows.
- **A repository per project** (spec 0095, REQ-HOST-018..021) — with
  `PROJECTS_STORAGE=github` (the default), **New project** and the first
  write that copies an example create a repository named
  `{PROJECTS_REPO_PREFIX}` plus a slug of the display name (default
  prefix `se-project-`, so **Electric Bike** is
  `se-project-electric-bike`) on `PROJECTS_REPO_OWNER`, or on the account
  that owns `GITHUB_TOKEN` when the owner is unset. The whole name is
  lower case, letters, digits and hyphens, at most 60 characters. A name
  already taken gets `-2`, then `-3`. The project id stays in
  `project.json` and does not change when the project is renamed; the
  repository name is chosen only at creation. The repository is private
  unless `PROJECTS_REPO_PRIVATE` is `false`. The app's files live in
  `PROJECTS_MODEL_DIR` (default `model`): the SysML files, `process/`,
  `views/`, `layout.json`, `project.json`, and `baselines/`. A README at
  the repository root is written once and says that folder is managed by
  System Explorer. Anything else in the repository (`docs/`, `src/`) is
  left alone. The starter files are committed and pushed before the page
  opens the project, even when autosave is on, and the code repository is
  not touched. Later saves, autosaves, baselines, and Save version stage
  and commit only that folder (never `git add -A` of the whole
  repository) and, before the push, fetch and rebase so a commit made
  outside the folder is kept. The clones live outside the code checkout
  (`PROJECTS_WORK_DIR`). On startup the server lists the owner's
  repositories and clones each one whose name starts with the prefix and
  whose `<model>/project.json` holds a usable project id. That list is
  the registry: there is no index file to drift out of date. A list that
  fails is a warning; the code checkout still serves, and the next New
  project shows GitHub's reason. `PROJECTS_STORAGE=legacy` keeps creating
  projects under `projects/` in the code repository. Projects already
  there keep committing there. A 401 or 403 from
  GitHub becomes a sentence the page shows, naming the permissions below,
  and the token is not in it. The permissions are a fine-grained token
  with **All repositories**, **Administration: Read and write**, and
  **Contents: Read and write**, or a classic token with the **`repo`**
  scope. A GitHub App is the later option (FEAT-049, FEAT-050). Moving a
  project that is already in this repository is described in
  [docs/hosting.md](docs/hosting.md).

Environment variables:

| Variable | Required | Meaning |
|---|---|---|
| `GITHUB_REPO` | yes | `owner/name` of the repo holding the model |
| `MODEL_PATH` | yes | model folder inside the repo; `.` when the model is at the repo root |
| `GITHUB_TOKEN` | yes | fine-grained PAT: All repositories, Administration read/write (create a project repository), Contents read/write. A classic token with the `repo` scope also works |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | yes* | the GitHub OAuth app used for sign-in |
| `SESSION_SECRET` | yes* | long random string that signs session cookies |
| `PUBLIC_URL` | yes* | the URL people open, e.g. `https://system-explorer.onrender.com` |
| `ALLOWED_USERS` | no | comma-separated logins; replaces the collaborator check |
| `GITHUB_BRANCH` | no | default `main` |
| `PULL_INTERVAL` | no | seconds between pulls, default `30` |
| `PORT` | no | default `8080` (most platforms set it) |
| `WORK_DIR` | no | where the clone lives, default `/tmp/system-explorer/repo` |
| `GIT_REMOTE` | no | clone URL override (non-GitHub host, or a local path for testing) |
| `GUEST_SIGN_IN` | no | `0` turns guest sign-in off, leaving GitHub sign-in only. Default on |
| `ALLOW_ANONYMOUS` | no | `1` turns sign-in off (*not needed then). Local testing only |
| `REVIEW_EMAIL` | no | the address the **Review** form's answers are e-mailed to (spec 0081); unset means `DEFAULT_ADDRESS` in `review.py`, `off` hides the form |
| `PROJECT_PASSWORD_<ID>` | no | locks that project until this password is entered. `<ID>` is the project id in uppercase with hyphens as underscores. Unset or blank leaves it unlocked. Never commit the value |
| `LEASE_TTL_SECONDS` | no | seconds without a heartbeat before an edit lease expires. Default `60`. Blank, zero, or not a number keeps the default. The lease is in this process only (spec 0101) |
| `LEASE_IDLE_SECONDS` | no | seconds without a model change before an edit lease expires, even if the page is still heartbeating. Default `900`. Blank, zero, or not a number keeps the default |
| `PROJECTS_STORAGE` | no | `github` (default) gives each new project its own repository; `legacy` keeps creating folders under `projects/` in `GITHUB_REPO` |
| `PROJECTS_REPO_OWNER` | no | account or organization that owns new project repositories. Unset means the account `GITHUB_TOKEN` belongs to |
| `PROJECTS_REPO_PREFIX` | no | start of each project repository's name, default `se-project-`. A slug of the display name follows it. Empty means legacy |
| `PROJECTS_MODEL_DIR` | no | the one folder inside each project repository that the app reads and writes, default `model`. One folder name, not a path |
| `PROJECTS_REPO_PRIVATE` | no | `true` (default) or `false`. `false` creates public repositories |
| `PROJECTS_REPO_BRANCH` | no | branch of each project repository, default `main` |
| `PROJECTS_WORK_DIR` | no | where those clones live. Default is a sibling of `WORK_DIR`. Must be outside the code checkout |

## Guided activities (`methodology/`, REQ-ACTV)

Eight core guided activities, then one optional addition, the benchmark
(specs 0042 and 0059). The first is **Describe the project** (spec
0083): what the project is about. The other seven follow the order of the
INCOSE handbook (specs 0025 and 0026). The order is the suggested one: the team may start, continue or
review any activity at any time. Each is named by what is done. The artifact it produces is its
output and, where it has one, its view. They are repository scripts, not
part of the installed viewer: the viewer only reads the SysML they write.
The declaration is [`methodology/product-development.yaml`](methodology/product-development.yaml).
The worked model is [`methodology/example`](methodology/example), an
infusion pump taken through all nine.

| # | Activity | Script | Output | View | Source activities |
| --- | --- | --- | --- | --- | --- |
| 1 | Describe the project | `project_description.py` | the project's description (doc of the system part def, or `overview.json`) | Overview | none (EC1) |
| 2 | Identify stakeholders | `stakeholder_analysis.py` | `stakeholders.sysml` | Stakeholders | TP02-A01 |
| 3 | Define the system context | `context_diagram.py` | `context.sysml` | Context | TP02-A02, TP04-A01, TP04-A02 |
| 4 | Define operational scenarios | `operational_scenarios.py` | use cases in the model | Use cases, and the activity diagram of each | TP02-A02 |
| 5 | Define stakeholder needs | `stakeholder_analysis.py --activity needs` | `stakeholder_needs.sysml` | Stakeholders | TP02-A03, PDD6-A10 |
| 6 | Define system requirements | `system_requirements.py` | `system_requirements.sysml` | System requirements | TP03-A02, TP02-A05, TP02-A06, TP03-A03, TP03-A04, PDD6-A11 |
| 7 | Decompose the system | `system_architecture.py` | `architecture.sysml` | Decomposition | TP04-A02, TP04-A04, PDD6-A16 |
| 8 | Define the interfaces | `system_architecture.py --activity interfaces` | `architecture.sysml` | Interconnections | TP04-A04, TP05-A02, PDD6-A16 |
| 9 (optional) | Benchmark competitive products | `competitive_benchmarking.py` | `benchmark.sysml` | Competitive benchmark | PDD6-A05, PDD6-A11 |

**Describe the project (spec 0083).** The first activity asks what the
product is, who it is for, and what it does for them, and records one or
two sentences (at most 400 characters) as the project's description: the
doc of the system part def, or the `overview.json` description of a
project that names no system. It is done whenever the Overview shows a
description, read from the model each time, so writing it in the
Overview counts too. A new project does not start with the sentence
"A new project. Say what the system is…". That sentence, and the older
"The system of interest. Later activities add its structure.", are not a
description: the activity stays open and the Overview says the
placeholder is still there. Describe the project writes the doc of the
system part def. When `project.json` does not name the system yet, the
name is taken from a state file (`system: Name`), recorded in
`project.json`, and the placeholder sentence is removed from the model
files. Chat tools `description_check` and
`description_apply`. It names no source activity: the mission statement
and Business or Mission Analysis are excluded by EC1, and this activity
only records what the team brings in.

**Optional additions (spec 0059).** An activity with `optional: true` in
the methodology file (and `optional=True` in `assistant/activities.py`)
is listed after the core activities. It is never the current activity,
is not counted ("The eight activities are finished"), and finishing it
offers no next activity. When the core is done, the opening, the
hand-off and the suggestions name the optional additions still open.

**The model is the only record (spec 0113, REQ-SSOT-001 to
REQ-SSOT-007).** What the team confirms about the system is in the
`.sysml` files and nowhere else. An activity reads its list from them and
changes them in place (`methodology/sysml_text.py`,
`methodology/model_record.py`). `process/` holds only what tracks the
work: the state of each activity, and the open issues of the requirements
in `process/system_requirements_review.yaml`. Deleting it loses no fact
about the system, and no analysis or agreement (spec 0122).

- *Edits by hand stay.* Comments, the order, the spelling and statements
  the tool does not know are kept. An apply writes only what changed in
  the list, and an apply without a change changes no byte of the model.
- *A change that cannot be made safely is refused.* Examples are removing
  a definition somebody wrote something into, or a file with an unclosed
  brace. The report names the file and the line, and nothing is written.
- *A name that goes.* When a change takes away a name another file still
  uses, the report names each line. That file is not changed.
- *An older project* still has its lists in registers (`process/*.yaml`).
  The first apply moves what only the register holds into the model and
  deletes the register. An edit in the explorer does the same.
- *When a register and the model disagree*, nothing is written and the
  report lists each difference. The team picks: `--keep register` or
  `--keep model` (`keep` in the chat tools). The tool does not choose.
- The lists are named below by the fields the tools take. The table in
  [specs/0113](specs/0113-the-model-is-the-source-of-truth.md) says where
  each field is in the model. It is standard SysML v2 only.

**Declaration.** Each activity has `methods`, a list. A method has an
`id`, a `name`, a `source`, `steps`, and `exit` rules, and `choose`, one
line on when a team picks it. The first method is the default. A method
with `extends: <id>` is that earlier method plus more: its steps and exit
rules come after the ones it extends. The words a list may use
(categories, relations, kinds, guiding questions, patterns, the
importance scale) are shared by all methods of an activity. Each activity also has a
`reference`, which names its sources directly (spec 0095). The ids are
those of the two extractions in the repository
`systems-engineering-task-map`: `activities` are the source activities
the guided activity draws on (`TPxx-Ayy` of the INCOSE handbook,
`PDD6-Ayy` of Ulrich and Eppinger), `tasks` the handbook tasks it carries
out, `methods` the methods of Ulrich and Eppinger it follows, and `steps`
their method steps. Only source activities that remain after the
exclusion (EC1 to EC5) are named. One guided activity may name several
source activities, and several guided activities may name the same one.
No guided activity uses an excluded source activity or its method: the
operational scenarios no longer name the process flow diagram PDD6-M33,
whose home PDD6-A31 is excluded (EC3, a service). There is no combined repository
between the sources and this file: until spec 0095 each guided activity
named one consolidated Activity (`CAxx`) of the Tailored Activity
Repository. A
method whose steps are the tool's own says so in its `source`. The
older single `method` mapping is still read.

**Every script.** `check` prints the method, what the model holds, the
exit rules, and notes that do not block. It does not write. `apply`
writes what changed in the model files, that activity's view, and its
process state, and says what it added, changed and removed. Exit code 0 means every exit rule is met, 2 means the
activity is open, 1 means the folder, the methodology file, or the list
is malformed, a register and the model disagree, or the change cannot be
made safely, and then nothing is written. `--methodology`
overrides the activities file. A script reads step text, labels, and
output paths from the declaration. An exit rule the script does not know
is an error, rather than a rule that looks enforced and is not. A
generated view keeps its name, description, pan, options, hidden edges,
and any saved position, and other view files are left as they are.

**Choosing and changing a method (spec 0027, REQ-ACTV-011 to
REQ-ACTV-015).** The method in use is recorded in the activity's state as
`method: <id>`; a state without it means the default. `--method <id>` on
`apply` switches and records it, and a later `apply` without it keeps
it. `--method` on `check` reports as if that method were in use and
writes nothing. An unknown id is refused with the list of ids, and
nothing is written. The exit rules in use are those of the method in use
and every method it extends. A switch keeps the list: a more
comprehensive method adds exit rules, and the report lists what is
missing; a simpler method keeps the extra data and drops the rules. The
apply that switched says "Method changed from X to Y" and names the rules
added or dropped. The report shows the method in use and its steps, then
the other methods with their `choose` line.

| Activity | Default method | More comprehensive method | It adds |
| --- | --- | --- | --- |
| Identify stakeholders | `guiding-questions` | `classify-and-rank` | a `relation` for every stakeholder (exit rule `each-has-relation`), the order, conflicts and agents in the descriptions |
| Define stakeholder needs | `need-per-stakeholder` | `five-step` (Ulrich and Eppinger, pp. 75-88) | on every need `primary` (a short phrase) and `importance` 1 to 5 (exit rules `each-need-has-primary`, `each-need-has-importance`), and optionally `statement`, the stakeholder's own words |

Under `five-step`, each primary need is written to
`stakeholder_needs.sysml` as a requirement of its own, named in
UpperCamelCase from the phrase, and each need under it has
`#refinement dependency from <need> to <primary>`. The Stakeholders view
shows the primary needs in a third column, and the explorer draws the
refine links. A need has its importance and its raw words as the
attributes `importance` and `statement`; its primary need is the
refine link, not doc text (specs 0071 and 0113). A primary name
that collides with a stakeholder, a need, or the system is refused.

**Who defines a name.** A part def is defined once. The stakeholder list
defines the system and the stakeholders. The context imports those and
defines only the external systems and the environments. The architecture
imports the system and defines the subsystems and components. A script that finds a name
already defined in another file imports that package.

### Identify stakeholders and Define stakeholder needs (`stakeholder_analysis.py`, REQ-ASSIST-005, REQ-ACTV-002)

Two activities, one script, one list. Identifying the stakeholders
is the first activity. Their needs are the fourth.

```
python methodology/stakeholder_analysis.py check <model-folder>
python methodology/stakeholder_analysis.py apply <model-folder>
python methodology/stakeholder_analysis.py apply <model-folder> --activity needs
```

**The list**, in `stakeholders.sysml` and `stakeholder_needs.sysml`. `system` is an
UpperCamelCase name (default `SystemOfInterest` when the key is omitted).
Each stakeholder has an UpperCamelCase `name`, an optional `description`,
an optional `category` of `customer`, `internal`, `regulatory`, or
`other`, an optional `relation` of `affected`, `influences`, or
`supports`, an optional `interacts` boolean, and a `needs` list. Each
need has an `id` such as `NEED-1`, an UpperCamelCase `name`, and a
`text`. The order of the list is the order of the stakeholders. Names
must not collide with each other or with the generated definitions
`Stakeholder`, `Customer`, `InternalStakeholder`, `RegulatoryStakeholder`,
`OtherStakeholder`, `OperationalContext`, and `StakeholderNeed`.

A need shared by more than one stakeholder stays under the first and adds
`also_stated_by`, a list of the other names (spec 0037). Each name gets its
own `stakeholder <role> : <Name>;` line, and each counts as having a
need. A name that is not on the list is an error. When the
assistant changes the list it keeps the field and drops names that are no
longer on it.

`interacts: true` means this stakeholder interacts with the system (an
actor; not necessarily a person). `interacts: false` means they have a
stake and do not interact. Omit the key when that has not been decided.

**Methods of Identify stakeholders.**

- *Stakeholder list from guiding questions* (INCOSE handbook, p. 110;
  Ulrich and Eppinger, p. 68). Write the list, then go through thirteen
  guiding questions and add anyone the list does not cover: who uses or
  operates the product, buys it, maintains or supports it, develops it,
  produces it, sells it, verifies or validates it, approves or regulates
  it, decides about it in the organization, owns the external systems it
  works with, is otherwise affected, opposes it, and speaks for a group
  that cannot be contacted. Each question names the class of the
  handbook or the textbook it comes from.
- *Classify and rank the stakeholders* (optional; INCOSE handbook, pp.
  107 and 110; Ulrich and Eppinger, pp. 68 and 79). Tag the relation to
  the system, put the list in order (the end user first, then the
  customer who decides to buy, then the customers inside the firm), tag
  a category, and note conflicts and agents in the description.

**Exit rules.** Identify stakeholders: `has-stakeholder` (the list names
at least one). Define stakeholder needs: `each-has-need` (every
stakeholder outside the team has at least one need, and at least one
stakeholder is not internal). The list is done before any need is
written. A missing need leaves the needs activity open and still writes
the model. A missing category or relation, or the tag `other`, does not
keep either activity open. Guiding questions asks the category
(customer, internal, regulatory, or other). A stakeholder with no
category is not treated as internal: the needs report asks for the
category and for a need. The need text is the doc. `statement` is
written only when the stakeholder's own words differ from that text.
An existing model that stored the same sentence in both is shown once.
An unknown category or relation, a duplicate id or name, a bad
identifier, `interacts` set to something other than `true` or `false`,
or a file that cannot be read is an error: nothing is written.
Empty need text is a wording note, not an error, and that
need still counts toward `each-has-need`.

**Internal stakeholders** (category `internal`: the team that develops,
produces, or sells the product; spec 0058). They stay on the list and in
`stakeholders.sysml`, but Define stakeholder needs does not ask them for
needs: `each-has-need` skips them and the report says "internal, no needs
asked". The assistant's `needs_apply` refuses a new need for one (a need
already recorded is kept). The Stakeholders view leaves out the internal
stakeholders, their needs, and the `InternalStakeholder` category; the
Traceability view leaves them out as well (see Views), and so do the
context and the assistant's scenario lanes unless the team asks.

**Auto-arrange.** The Stakeholders, Context, Competitive benchmark and
Decomposition views have an Auto-arrange button. It moves only a box that
overlaps another, to the nearest free place, and leaves every other
position where it is. It says that nothing overlaps only when no two
boxes do (spec 0123, spec 0124).
A position the team saved stays until that click. A new element an
activity places, when the view has no saved position for it, is moved
off a box already placed.

**Notes that do not block done.** They are printed when the list
names at least one stakeholder, and are not stored in the process state.

- **Who might be missing** (Identify stakeholders). The guiding
  questions that nobody on the list seems to answer. A question looks
  answered when a stakeholder's name, description, or category matches a
  small word list. Name-only words such as `patient` match the
  stakeholder's name, so "on a patient" in the surgeon's description
  does not count as a patient. Need text is not scanned. `regulatory`
  answers "who approves or regulates". The activity can still be done.
- **Need wording** (Define stakeholder needs). Empty text; fewer than
  four words; vague wording (`user-friendly`, `fast`, `easy`,
  `adequate`, `flexible`, and a few like them); ` and ` or ` or `, which
  may hide two needs; a named component or technology (`sensor`,
  `bluetooth`, `software`, and a few like them). The script does not ask
  for shall, units, or EARS. That check on system requirements is still
  open (FEAT-023).

**apply** writes:

- `stakeholders.sysml` — abstract category definitions, one `part def` per
  stakeholder specializing its category (`OtherStakeholder` for `other`,
  `Stakeholder` while it is unset), the system of interest, and an
  `OperationalContext` that composes them. The doc holds the
  description. The relation and `interacts` are attributes
  (`attribute relation : StakeRelation = StakeRelation::affected;`,
  `attribute interacts : Boolean = true;`), left out while undecided.
- `stakeholder_needs.sysml` — a `StakeholderNeed` requirement definition
  and one requirement usage per need, with the need text in `doc` and a
  `stakeholder` feature typed by that stakeholder's part def
  (REQ-PARSE-004). The doc does not repeat the stakeholder or the
  primary need, which the model holds as relationships (spec 0071); an
  element with nothing left to say has no `doc`. The needs activity always writes it. The list
  activity writes it only once a need or the file exists, so the model
  never keeps a need of a stakeholder who is gone.
- `views/stakeholders.json` — the **Stakeholders** view, in columns from
  left to right: the abstract `Stakeholder`, the categories of the method
  (each level with its first stakeholder, unused ones underneath), the
  stakeholders, and each stakeholder's needs (spec 0039,
  REQ-ACTV-019). The classification columns are at negative x, so a
  saved view keeps its positions; use **Fit view** to see them.
- `process/stakeholders_state.yaml` or `process/needs_state.yaml` — the
  state of the activity that ran: methodology id, activity id, `open` or
  `done`, the outputs, and the exit-rule results.

Without a list, `apply` writes the open state file and no SysML. A
`part def` that specializes one of the categories is on the list, also
when a person wrote it.

**Names from before the rename (REQ-ACTV-005).** Until spec 0025 a need
was a "user need": `user_needs.sysml`, package `UserNeeds`, definition
`UserNeed`, and one `process/state.yaml` for both activities. A folder
that still has them opens and is read. The next apply of either activity
writes the new files, moves a position saved under `UserNeeds::` to
`StakeholderNeeds::`, writes both new state files, and removes
`user_needs.sysml` and `process/state.yaml`, so the model does not
define each need twice. `check` says what apply would remove. A view
written by hand that names `UserNeeds::...` is not rewritten.

`validate_register(register)` returns the same structural errors `apply`
would refuse, without writing a file. The assistant uses it before it
writes a list the team has confirmed. `load(folder)` returns the list as
the model has it.

### Define the system context (`context_diagram.py`, REQ-CTX)

The second activity. It names the system of interest and lists the
people, external systems, and places that interact with it. One line
says what crosses the boundary. The result is the context diagram.

```
python methodology/context_diagram.py check <model-folder>
python methodology/context_diagram.py apply <model-folder>
```

**Method.** The tool's own steps: neither source gives a method for a
context diagram, and the declaration says so. Name the system and write
one line of purpose. List everything outside it that interacts with it,
taking the people from the stakeholder list, and tag each as `person`,
`system`, or `environment`. For each, write one short line on what flows
or happens across the boundary. Direction (`in`, `out`, or `both`) is
optional. The assistant does not ask about internal stakeholders (the
developing, producing, or selling organisation, management, suppliers):
they are not on the context unless the team asks. An organisational view
for them is planned as its own activity (ROADMAP FEAT-047). Test:
`test_prompt_offers_replies_and_skips_internal_stakeholders_on_context`.

**Stakeholders and context (REQ-ACTV-003).** A stakeholder is anyone
with an interest. A context entity is something that interacts with the
system. A person on the context is therefore a stakeholder. Both
commands list the people on the context who are not on the stakeholder
list, or say that there is no list yet. The note never keeps the
activity open, and it is stored as `hints` in the state. A context with
no person prints no such note.

**The list**, in `context.sysml`. `system` is an
UpperCamelCase name. `purpose` is one line. Each entity has a `name`, a
`kind`, an `interaction`, and an optional `direction`.

**Exit rules.** The system is named and has a purpose, at least one
external entity is listed, every entity has a kind, and every entity has
an interaction line. A missing purpose, kind, or interaction leaves the
activity open and still writes the model (`ExternalEntity` when the kind
is unset, and no connection when the interaction is unset). An unknown
kind, a bad direction, or a bad name is an error: nothing is
written.

**Prompts.** "Who or what supplies power, data, or material?" and "Where
is it used, stored, or transported?" are printed on every check and
apply. They do not change the exit code. Who maintains the product is
now a guiding question of the stakeholder list.

**apply** writes:

- `context.sysml` — abstract `ExternalEntity`, `Person`, `ExternalSystem`,
  and `Environment`; a part def for each entity that is not already
  defined in another file, specializing its kind; the system part def
  when it is not already defined; and `part def SystemContext` with
  `part <system> : <System>` (named after the system; an older file
  that says `part system` keeps it), one part per entity, and one `connection` per
  interaction. The purpose is `doc Purpose` of `SystemContext`. The
  interaction line is the connection's `doc`, and the direction its
  attribute `direction`. Direction
  `out` connects the system to the entity. `in`, `both`, and an omitted
  direction connect the entity to the system. In the example the system
  and all four people are defined in `stakeholders.sysml` and are
  imported. `SystemContext` is the boundary. `OperationalContext` lists
  who has a stake, including roles that do not cross this boundary.
- `views/context.json` — the **Context** view. The system is in the
  middle and the entities sit on a circle around it. A new file has no
  saved camera, so the explorer fits the circle on screen. Saved
  positions are kept; a new entity goes on the circle around where the
  system is now, so moving the system does not leave new entities
  behind at the old centre (spec 0041).
- `process/context_state.yaml` — open or done, the entities, the notes,
  and the exit-rule results.

Without a list, `apply` writes the open state file and no SysML.

**Add an external entity on the diagram (spec 0038, REQ-CTX-008).** SysML
has no "context element". Something outside the system is an *external
entity*: a `part def` specializing `ExternalEntity` through its kind, a
`part` in `SystemContext`, and a `connection` to the system. In both
modes a context view shows **Add external entity** on its edit bar at the
top centre (spec 0057), and a right-click on the canvas offers the same. The dialog asks for a
name, a kind, an optional interaction line, and a direction. The server
adds the entity to `context.sysml` through the context tool. A name
already on the context, the system's own name, an unknown kind or
direction, or a new parser warning is refused and writes nothing. A
context written by hand without `SystemContext` is not edited. With no
context yet, one is started with the system of the stakeholder list. The
entity lands where the canvas was right-clicked, or beside the others.
Undo restores `context.sysml`, the state file, and the view. Routes:
`GET /api/context` (kinds, directions, entity names, whether the
context can be edited) and `POST /api/context` with
`{action: "add_entity", name, kind?, interaction?, direction?}`.

### Define operational scenarios (`operational_scenarios.py`, REQ-ACTV-006)

The third activity. A scenario is one use of the product as an activity
diagram: a use case with steps, a lane for whoever does each step, and
the order. It does not record what is handed from one step to the next
(spec 0031).

```
python methodology/operational_scenarios.py check <model-folder>
python methodology/operational_scenarios.py apply <model-folder>
```

**Method.** The tool's own steps for the handbook's tasks on operational
scenarios (p. 108, INCOSE-024 and -026): list the uses and who takes part
in each, pick one, list its
steps, put them in order with who does each, and walk through the
result with someone who knows the use.

**The use cases.** The team draws the diagram in the explorer, or the
assistant does through `edit_activity` (see *Activity diagrams*). This
script reads the use cases in the model with the explorer's parser. It
never changes a use case.

**Exit rules.** `has-scenario` (one use case has at least one step),
`each-step-has-performer` (every step is in somebody's lane), and
`steps-are-ordered` (every step has a step before it and after it,
counting the start and the end). One finished scenario is enough.

**Second method: Operational and other life cycle concepts (spec 0076,
REQ-ACTV-030).** `life-cycle-concepts` extends the process flow so that the
activity covers every remaining task on the operational and other life
cycle concepts of TP02-A02 (INCOSE-023, -024, -026 and -028; the
risks, INCOSE-029, are excluded by EC2). The team goes through the stages
transition, operation, maintenance and disposal. Each stage gets a use case
with steps, or a reason why it does not concern the product. For each
person who does a step, the team notes what they must know or be able to
do and what is easy to get wrong. It lists the constraints on the solution
(or says there are none) and writes the operational concept last, as one
paragraph. These go into `life_cycle.sysml` (spec 0113, which reverses
the working record of spec 0076): the operational concept as a named
`doc`, and the rest as metadata on the package and the use cases.
`scenarios_apply` takes them part by part. The script refuses a stage, a
use case or a person that is not there. The team turns a constraint into
a system requirement later. Four exit rules are added: `each-stage-considered`,
`each-person-has-usability`, `constraints-listed` and
`has-operational-concept`. The state gets `life_cycle`, a summary.

**Activity view (spec 0029, REQ-ACTV-016).** `apply` writes
`views/activity-<use case>.json` for each use case that has no activity
view yet: kind `activity`, named "Activity — <use case>", the file the
explorer writes when it opens an activity. A view that already shows the
use case is left alone. The assistant opens the view it wrote.

**Use cases view (spec 0111, REQ-ACTV-038).** `apply` also writes
`views/use-cases.json`: every use case, everyone connected to one, and
every stakeholder who interacts with the product (`interacts: true`, not
internal) and is in none yet, so a missing use case shows as a person with
no line. The system is left out, because the context's connections would
join everyone to it. Positions, the name and elements the team added stay. A
stakeholder or use case taken off the view comes back on the next apply;
one that left the model is taken out. The chat opens this view while the
uses are listed, and the activity once one has steps.

**Life cycle view (spec 0122, REQ-ACTV-044).** `apply` writes
`views/life-cycle.json` when the project has `life_cycle.sysml` and no view
of the kind `life-cycle` yet. A project on the default method has no such
file, so it gets no new view. The view is written once: a new name and
everything else in it stay. When the team has a view file of that name
already, the new one is `life-cycle-2.json`. When an apply changed the
concepts, the chat opens this view. What it shows is under *Views*.

**Notes that do not block.** A performer who is neither on the
stakeholder list nor on the context is listed. The note is left out
when the folder has neither list. Also listed (spec 0111,
REQ-ACTV-039) are a stakeholder who is connected to a use case with steps
and does none of them, and a stakeholder who interacts with the product
and is in no use case. Nobody is removed automatically.

**New people in the chat (spec 0111, REQ-ASSIST-031).** In a project with
a stakeholder list or a context, `edit_activity` does not write a lane
for somebody who is not in the model. The assistant asks whether the
person is new, and passes `newPerson` when the team says so.

**apply** writes `process/scenarios_state.yaml`: open or done, each
scenario with its number of steps and its performers, the notes, and the exit-rule results.

**Where a new use case is written (REQ-ACTV-007).** A new use case goes
to the first `.sysml` file that no activity keeps its list in. When there
is none, it goes to `scenarios.sysml`, which imports the packages of the
others.

### Benchmark competitive products (`competitive_benchmarking.py`, REQ-ACTV-020, REQ-ACTV-021)

An optional addition, listed last (specs 0042 and 0059). The team lists the products it competes
with, one line on each, and notes what it takes from each. It is kept to
a minimum for now (spec 0093): there are no scores per need. Measures of
merit, and a comparison of products and concepts against them, are
future work (ROADMAP FEAT-014). It carries out the source activity
PDD6-A05 (Ulrich and Eppinger pp. 16-18). PDD6-A05 has
no method of its own; the reference names PDD6-M11 step PDD6-047
(p. 99, from PDD6-A11) with it; of that step the tool keeps only the
list of competing products, not the chart of perceived satisfaction of
the needs. It does not read the stakeholder needs. It is never the
current activity: the team starts it from the chat or the Overview at
any time.

```
python methodology/competitive_benchmarking.py check <model-folder>
python methodology/competitive_benchmarking.py apply <model-folder>
```

- `benchmark.sysml` — the list: package `CompetitiveBenchmarking` with an
  abstract `CompetingProduct`, and per product a
  `part def <Name> :> CompetingProduct` with the description as its doc
  and `lesson` as an attribute. `ratings` in an older register are not
  carried over, and the report says so.
- `views/benchmark.json` — "Competitive benchmark": `CompetingProduct`
  above, the products in a row below. Saved positions are kept.
- `process/benchmark_state.yaml` — the state.

The method is "List of competing products" (`competitor-list`): list,
then learn. Exit rules: `has-product`, `each-product-described`,
`each-product-has-lesson`. Without a product, the activity is open and
`apply` writes only its state. A name used
twice, and a name the model already uses (the system, a stakeholder,
`CompetingProduct`) are refused, and nothing is written. The assistant
tools are `benchmark_check` and `benchmark_apply`; the assistant asks for
the products and the lessons, and does not ask for or invent a score.

### Define system requirements (`system_requirements.py`, REQ-SYSREQ)

The sixth activity. A need says why. A system requirement says an
observable property of the system. The design, later, says how.

```
python methodology/system_requirements.py check <model-folder>
python methodology/system_requirements.py apply <model-folder>
```

**Method.** The tool's own steps: the EARS patterns are in neither
source, and the declaration says so. Pick a stakeholder need from
`stakeholder_needs.sysml`. Write one or more system requirements for it.
The subject is the system. The text is `The <system> shall ...`, using
an EARS pattern as a guide (ubiquitous, event-driven `When ...`,
state-driven `While ...`, unwanted `If ... then ...`, optional
`Where ...`). Keep each requirement singular and verifiable, and do not
prescribe a design. Record the derive trace back to the need.

**The list**, in `system_requirements.sysml`. `system` is the subject
(taken from the stakeholder list when it is omitted). Each requirement has an `id` such as `REQ-1`, an
UpperCamelCase `name`, a `need` id from `stakeholder_needs.sysml`, and a
`text`. A need that is not a system requirement yet is listed under
`deferred` with a `reason`. A need cannot be both derived and deferred.

**Exit rules.** `needs-present` (stakeholder needs are available) and
`each-need-addressed` (every need has at least one system requirement or
an explicit deferred reason). An untraced need leaves the activity open
and still writes the requirements that are valid. An unknown need, a
duplicate id or name, or a file that cannot be read is an error: nothing
is written.

**Two more methods (specs 0077 and 0078, REQ-ACTV-031, REQ-ACTV-032).**
`specified`, "Specified and verifiable requirements", extends `ears`. Each
requirement gets:
- a `kind` (function, performance, constraint, interface);
- for performance, a `metric`, `unit`, `marginal` and `ideal` value
  (Ulrich and Eppinger's target specifications, PDD6-M11 steps 1 and 3);
- `critical` (safety, regulation, risk, none);
- a `verification` method (inspection, analysis, demonstration, test) and a
  `criterion`;
- a `rationale` where it is critical or a constraint.

Each step the system does in a scenario is covered (`scenario_steps`,
`UseCase: Step`) or in `deferred_steps`. Each constraint of the life cycle
concepts (spec 0076) is carried (`constraint`) or in
`deferred_constraints`.

`agreed`, "Reviewed and agreed requirements", extends `specified` and adds:
- the `analysis` of the needs and the requirements as sets (the tool also
  flags two requirements with the same text);
- `issues` with their `resolution`;
- a review per stakeholder who has a need (`reviews`, `agreed: true`).

After agreement the assistant suggests a baseline on the Overview.
Together, the three methods carry out all 18 tasks the reference names
(spec 0095). `system_requirements_apply` keeps a part that the call omits.

*Where it is (spec 0122, REQ-SSOT-009).* `system_requirements.sysml` has
the attributes, the deferred steps and constraints, the resolved issues
(`@ResolvedIssue`), the analysis (`doc RequirementsAnalysis`) and one
review per stakeholder:
`@StakeholderReview about Nurse { agreed = true; date = "..."; notes = "..."; }`.
A review that changes is changed in place. Only the open issues are in
`process/system_requirements_review.yaml`, which goes when there is none.
The System requirements view shows the analysis, the resolved issues and
the reviews in the section **Review** (see *Views*).

*An older project.* The first `apply` moves the analysis and the reviews
from the YAML file into the model. When the model already says something
else, nothing is written and the differences are listed, until the team
says with `keep` which one is right (`register` is the file). An entry no
activity reads is named in the report, because it does not go into the
model.

**Hints.** Missing `shall`, a vague word, `and/or`, and a sentence that
matches no EARS pattern are printed and do not change the exit code. The
vague words include `fast`, `easy`, `adequate`, `some`, and, since spec
0060, `normal`, `typical`, and `usual`: each stands for something the
requirement does not say. The assistant passes a hint on to the team and
asks whether to change the requirement (see **Challenging an open
answer** under SE assistant).

**apply** writes:

- `system_requirements.sysml` — a `SystemRequirement` requirement
  definition, one requirement usage per requirement (`subject` is the
  system, text in `doc`, and the specification fields as attributes
  when they are given), and a book-form derivation connection
  from that requirement to its one need:
  `#derivation connection { end #original ::> need; end #derive ::> req; }`.
  A deferred need is a comment about that need,
  `comment DeferredNeed5 about <need> /* Deferred: <reason> */`.
  The explorer draws the connection as a derive edge (REQ-PARSE-015)
  and shows the reason in the requirements table (REQ-VIEW-056).
- `views/system-requirements.json` — the needs and the requirements
  derived from them. The explorer shows it as a table grouped by need
  (spec 0087); the positions it saves (two columns, needs beside their
  requirements) are kept for a diagram.
- `process/system_requirements_state.yaml` — open or done, the coverage
  of each need, and the hints.

Without a requirement, `apply` writes the open state file and no SysML.
A folder that still has `user_needs.sysml` is read from that
file, and the requirements import the package it defines.

### Decompose the system and Define the interfaces (`system_architecture.py`, REQ-ACTV-008, REQ-ACTV-009)

The seventh and eighth activities. One script, one list.

```
python methodology/system_architecture.py check <model-folder>
python methodology/system_architecture.py apply <model-folder>
python methodology/system_architecture.py apply <model-folder> --activity interfaces
```

**Methods.** Both come from the method for establishing the product
architecture of Ulrich and Eppinger. Decompose the system uses its
steps 1 and 2 (pp. 193-196): list the elements, where an element is a
function or a known component; group them into subsystems (the
method's *chunks*); describe each subsystem and component in one line;
say which system requirements it covers. Define the interfaces uses its
step 4 (p. 198): for each pair of subsystems or components that work
together, what is exchanged; which one carries each interaction of the
context; and the interactions nobody intended.

**Words.** A *subsystem* is a part of the system itself; a *component*
is a part of a subsystem, or of another component (spec 0069).

**The list**, in `architecture.sysml`. `system` is
taken from the context or the stakeholder list when the key is omitted.
`subsystems` lists the subsystems. Each has an UpperCamelCase `name`, a
`description`, and optional `requirements` and `components`. A
component written like a subsystem (a `name`, a `description`, optional
`requirements` and `components` of its own) is a part of the subsystem
that lists it and is drawn below it; a component written as words only
("a thermostat") is noted in the subsystem's text. A name is listed
once. Each interface has `from`, `to`, and `item`, an optional `kind`
of `material`, `energy`, `signal`, or `mechanical` (mounting, support,
or a force), and an optional `incidental`
boolean (spec 0100). `from` and `to` are subsystem or component names. One of them
may be a name on the context. A carrier such as a frame is not given
one link to every part it holds. As the tools take it:

```yaml
subsystems:
  - name: CleaningMechanism
    description: Vacuums debris and cleans floors
    requirements: [REQ-1, REQ-2]
    components:
      - name: VacuumMotor
        description: Generates suction
      - a brush roll
```

A register from before spec 0069 (`chunks:`, each with `elements:`)
is still converted: an element that is also a chunk is a part of the chunk
that lists it (spec 0066). A register with both `subsystems` and `chunks` is refused.

**Exit rules.** Decompose the system: `has-subsystems` (at least two),
`each-part-described` (every subsystem and component), and
`each-requirement-satisfied` (every system requirement is satisfied by
at least one subsystem or component; a model with no system requirements
meets this). Define the
interfaces: `each-subsystem-connected` (every subsystem has at least one
interface, its own or one of its components') and
`each-context-interaction-assigned` (every entity of the context that
has an interaction line appears in an interface with a subsystem or
component). A folder with no system context, or a context with no
external entities, does not meet this rule (spec 0097, REQ-ACTV-036).
The team records `context: none` (`doc NoExternalEntities` in the
architecture) when the system really has none; `interfaces_apply` takes that as `context`. A
context that does name entities is still checked, note or not.
A gap leaves the activity open and still writes the model. A name that
is already a part def in another file, or the name of a requirement, a
need, or any other definition there (spec 0067; the report suggests
`<Name>Module`), a name listed twice, a component inside itself, a
requirement id that is not in `system_requirements.sysml`, an interface
end that is neither a subsystem, a component, nor a name on the
context, an interface with both ends outside the system, a part
connected to itself, or a bad kind is an error: nothing is
written.

**Note that does not block** (Decompose the system). A subsystem that
covers no system requirement (counting its components). A missing power
part or communication part is the same kind of suggestion: it is never
an exit check. A requirement nothing covers is the exit rule
`each-requirement-satisfied`, not this note.

**apply** writes:

- `architecture.sysml` — a `part def` per subsystem and component, and
  `part def <System>Architecture` that specializes the system, holds one
  part per subsystem, and has one `connection` per interface inside the
  system, with the item as its `doc` and the kind and `incidental` as
  attributes. A component is a `part` of its
  subsystem's def, and a connection names it by its path
  (`cleaningMechanism.vacuumMotor`). The doc of a subsystem or component
  is its description, plus its components not modeled yet. It does not
  repeat what the model already holds (spec 0092, REQ-ACTV-035): the
  requirements it covers are `satisfy` relations, and are named in the
  text ("Covers: ...") only when no satisfy can be written for them. An
  interface to something outside the system is a connection in
  `part def <System>InContext :> SystemContext`, between a part of the
  context and a part of the architecture (spec 0113). When no other file
  defines the system, this file does.
  Each part def also has one `satisfy '<REQ-id>';` per requirement it
  covers that `system_requirements.sysml` defines, and the package then
  imports that file's package, so the Traceability view draws the part
  with a «satisfy» line (spec 0088, REQ-ACTV-034).
- `views/decomposition.json` (Decompose the system) — a tree: the
  architecture definition on top, its subsystems below it, and the
  components of a subsystem below that subsystem. Saved positions are kept; a new box is not
  put on top of a kept one. The explorer draws no connectors on it, and
  no label on its lines (spec 0073).
- `views/interconnections.json` (Define the interfaces) — the subsystems
  and components that a connection inside the system touches, on a
  circle; while there is no such connection yet, all of them (spec 0074).
  The explorer draws each connection between them with its
  label, which includes the kind (`Mounts the motor (mechanical)`),
  and no composition line from a subsystem to its components (spec 0068).
  The legend stays the legend of arrow styles.
- `process/decomposition_state.yaml` or `process/interfaces_state.yaml`.

Without a subsystem, `apply` writes the open state file and no SysML.

## SE assistant (`src/assistant/`, REQ-ASSIST)

An AI-powered modeling assistant integrated into the System Explorer viewer
as a collapsible chat panel. The assistant guides teams through the
product-development methodology, helps capture stakeholder needs, and
generates SysML models.

**UI.** A "Chat" button in the toolbar opens a side panel with the
assistant conversation. The panel slides in from the right and can be
toggled or closed. It is open when the page opens, on any screen wider
than 720 pixels, without taking the keyboard focus; closing it lasts for
the open page only (spec 0052). When the assistant is not configured (missing
`ASSISTANT_BASE_URL` or `ASSISTANT_MODEL`), the panel displays a clear
message and the explorer continues to work normally.

**What the conversation is about (REQ-ASSIST-030, spec 0103).** The line
above the messages reads **Guided activity: <name>** or **Free
conversation**. It starts on the activity the opening message continues or
offers. It follows the activity the team starts from the Overview, from a
move-on chip or by name, and the activity a turn writes to. **Just chat**
on the Overview makes it free. It is stored with the transcript
(`activity`), and hidden while the chat cannot be used. It does not change
what the assistant is told.

**Settings locally (REQ-ASSIST-020).** `system-explorer <folder>` reads the
`ASSISTANT_*` settings from the environment, then from a `.env` file in
the current directory or the tool's repo root (the current directory's
file wins). A real environment variable that is set and not blank wins
over both files. Hosted mode does not read `.env`. On start the explorer
prints `SE assistant enabled: <base url> model <model>` when the chat is
available.

**Routes.** `GET /api/session` returns the opening message, configuration
status, the model folder, `activity` (the guided activity the opening
message is about, or `""`), and (in hosted mode) the signed-in login.
`POST /api/chat` returns `activity` too, for the turn.
`POST /api/chat` takes `{"messages": [{"role", "content"}]}` of user and
assistant turns and returns the updated transcript plus short notes for
tools that ran. The panel sends at most the last 40 of those turns. A
tool note is included in the assistant turn it follows. Both routes
require authentication: GitHub session in hosted mode, HTTP Basic Auth in
local mode (when `SE_AUTH_USER` and `SE_AUTH_PASSWORD` are set). A body
that is not JSON is answered 400. Locally, the explorer's request checks
apply (see **Server**), and `python -m assistant` applies the same checks
while it is bound to a loopback address.

**Replies are untrusted text (REQ-ASSIST-014).** The panel escapes `<`,
`>`, `&`, `"`, and `'` in a reply before it renders bold, code, and
links. A link is rendered only for an `http://` or `https://` target, with
`rel="noopener noreferrer"`. Any other target is shown as
`label (target)`.

**One project (REQ-ASSIST-018, REQ-ASSIST-019, spec 0022).** The
assistant works on the project that is open and on no other.

- The system message starts with the project's name and the rule that
  nothing is brought in from another project. Names in the instructions
  (Nurse, Patient) only show the form of an answer.
- The suggestions under the opening message are built by the server from
  that project's own `process/` state, at most three, and follow the
  first activity that is not done. A stakeholder with no need gives
  "What does `<name>` need?". An untraced need gives "Write a system
  requirement for `<need id>`". A finished project gives "Review the
  requirements of `<system>`". A new project gets "What is a stakeholder?
  Give me an example", "Give me the 20 most common stakeholders", and
  "Which method should I pick?". When the activity before is done and
  this one has not started, the first chip moves on, such as
  "Stakeholders are done for now, let's create the first context diagram
  draft". After a reply, `POST /api/chat` returns `suggestions` too: a
  reply that asks something ends with `[[replies: Yes | No, change it]]`,
  which the server takes out of the text and sends as chips: two or
  three for a yes-or-no or an open question (Yes first for a yes-or-no
  question), and now and then one that moves on, such as "The context
  looks good for now, move on to the next step". When the reply lists
  options to choose from (use cases, names, methods), every option gets
  its own chip, by name and in the listed order, followed by one such as
  "Something else" (REQ-ASSIST-025, spec 0061). The panel shows at most
  eight chips under one reply, so the assistant lists at most seven
  options at a time. A turn that finished an
  activity puts the move-on chip first. The panel shows the chips under
  that reply until the next message. Tests: `test_replies_line_becomes_chips`,
  `test_every_listed_option_gets_a_chip`,
  `test_finishing_an_activity_puts_the_move_on_chip_first`. A general
  question like these gets a
  general answer with generic examples, which go into the project only
  when the team asks. A line names something only when it is
  in that state. `GET /api/session` returns them as `suggestions`.
  Switching project drops the previous project's lines.
- `POST /api/chat` takes an optional `project`, the id the panel shows.
  If another tab has opened a different project since, the turn is
  answered 409 and no tool runs.
- With no project open, `GET /api/session` says "Open a project to use
  the assistant" and returns no opening, no suggestions, and no folder.

**What the chat reads (REQ-ASSIST-015).** The assistant is given the
`.md`, `.txt`, and `.csv` files in the open model folder. While the
workspace-root model is open, `projects/` is skipped, so the chat does
not read another project's files.

**Write to diagram.** The icon button above **Send** (spec 0089) sends,
as the team's turn, a request to write everything the conversation has
agreed into the model now, without asking to confirm first, and names
the view on screen. The open view's layout is saved first. After the
reply the model reloads and the result is shown on that same view, even
when no tool reported a change; a view the turn moved away from is opened
again. The button is disabled until the team has written something, and
it leaves a draft in the input box alone.

**Write as you go (REQ-ASSIST-028, spec 0094).** In a guided activity
the assistant writes each entry as soon as the team confirms it: a
stakeholder, a need, an entity of the context, a requirement, a
subsystem, an interface, a product. It calls the activity's apply in
that turn with what is new, then asks for the next
one, so the diagram grows during the conversation instead of at the
end of the list. An apply that leaves the activity open is expected
meanwhile, and its open exit rules are not read out after each entry.
When the team says the list is complete, the assistant applies once
more with `complete` and ends without a question. For a scenario,
`scenarios_apply` runs right after the use case is added, so its
activity view exists, and each confirmed step appears on it. The
explorer's closing line ("… is complete. Please read the diagram …
Next is …") is added only when that apply reports Status: done and the
team has confirmed the list is complete: the apply's `complete`
argument is true, or the team's last message says so (complete, that's
all, move on, done). A reply that ends with a question does not get the
line. Status: done by itself is the exit rules, which a list can meet
after its first entry while the assistant is still asking (spec 0097,
REQ-ASSIST-029). The move-on chip is still offered when the activity's
state becomes done.

**Transcript.** The conversation is stored in the browser's
`localStorage`, not in the model folder. The key is
`sx-chat:<login>:<project id>` (the login is empty for local
`system-explorer`). A reload or a new browser session shows that
project's user messages, assistant messages, and tool notes. Switching
project loads the other transcript. **New conversation** clears the key
and shows the opening message. At most 80 messages are stored. Only
`role` and `content` are written, so the API key is not in the transcript.
A file under `process/` was not used: Render's disk is ephemeral unless
the file is committed, and committing one person's chat would publish it
to everyone with access to the model repo.

**Provider.** `POST {ASSISTANT_BASE_URL}{ASSISTANT_CHAT_PATH}` with an
OpenAI-compatible `/chat/completions` JSON body. `ASSISTANT_AUTH=bearer`
(default) sends `Authorization: Bearer {ASSISTANT_API_KEY}`.
`ASSISTANT_AUTH=api-key` sends the key in the `api-key` header instead.
The key is never written to the page, transcript, or model files. Set
`ASSISTANT_BASE_URL`, `ASSISTANT_API_KEY`, and `ASSISTANT_MODEL` to enable
the assistant; leave them unset to run the explorer without AI features.

**An open activity** (spec 0106) is continued in a few sentences: which
activity, how many points of its exit rules are open, the first one, and a
question whether to start there. The full state goes to the assistant with
every turn, so it can list the rest. Test:
`test_an_open_activity_names_one_point_and_the_count`.

**First message.** A model folder with no activity state starts with the
fixed greeting: a new project starts with the stakeholders. The two
methods of Identify stakeholders follow as a bullet list (name in bold,
when to choose it), and the message closes with one question: what the
system is called and who uses it. Wherever an activity with more than
one method is offered, the methods are listed the same way. The chat
renders consecutive `- ` lines as one bullet list (not inside a code
block). Tests: `test_new_folder_opens_with_the_greeting`,
`test_dash_lines_become_one_bullet_list`. When an apply finishes an
activity, the reply ends with a review line: read the diagram, check it,
drag the elements to rearrange them if needed, and say when it looks
right; then it names the next activity. The next activity starts only
after the team confirms. The reply gives no explorer address: the chat
is inside the explorer. Test:
`test_a_finished_activity_asks_for_a_review_before_moving_on`. The
core activities are walked in order, and the first one that is not done
is the current one (an optional addition never is). When it has started,
the opening continues it and names the unmet exit rules. When it has
not, the opening says which activity is finished and offers the current
one. When all seven are done, the opening says so, names the optional
additions still open, and waits for a start, a review or a change.
**Any activity at any time (spec 0059).** The order is a suggestion,
not a gate: when the team asks for an activity ("Let's start Define
system requirements", or a button on the Overview), the assistant works
on that one with its tools, even while an earlier one is open, and says
what is missing when it needs the output of another. Not every message
is about an activity: a question or a discussion gets a direct answer,
and the assistant does not steer back to an activity unless asked. A folder
that still has one `process/state.yaml` from before the activities were
split is read: the list counts as done when that file names a
stakeholder, and the needs keep its status. The suggestion chips follow
that opening.

**Challenging an open answer (REQ-ASSIST-024, spec 0060).** The
assistant does not write down whatever it is told. Before it repeats an
answer back for confirmation or passes it to a tool, it reads the answer
as someone outside the team would, and asks about what is left open: a
word two people could read differently (typical, normal, quick, easy), a
number without a unit or without its conditions, a scope that was not
said, a statement nobody could check, a solution where a need was asked
for, or a contradiction with what the project already holds. An answer
such as "30 minutes for a typical room" gets the question what a typical
room is before any requirement is proposed.

- One open point at a time, the most important first. The assistant asks
  what the team means and does not supply a value of its own.
- One of the reply chips keeps the answer as it is. The assistant pushes
  once on each point: when the team keeps their words, it records them,
  says in one line what stays open, and goes on. An apply is not held
  back.
- How strict depends on the activity. A system requirement is proposed
  only when two people could run the same test on it and agree on pass
  or fail, or the team keeps the point open. A stakeholder need may stay
  in loose words: there the assistant challenges a solution, two needs in
  one, or a missing why, and does not ask for numbers.
- A hint or a wording note from a check or an apply is passed on to the
  team with the entry it is about. It does not keep the activity open.

This is a prompt rule in `src/assistant/agent.py` (all activities) and
`src/assistant/activities.py` (requirements and needs). Test:
`test_prompt_tells_the_assistant_to_challenge_an_open_answer`.

A name is UpperCamelCase that splits into plain words, such as
`MotorCutOffAt25KilometresPerHour`, and the sentence a person would say
goes in the element's doc (spec 0100). The assistant does not abbreviate
(`KmH`, `Hmi`). On Define the interfaces it does not draw one link from
a frame to every part the frame holds.

**Tools.** Each activity has a check tool and an apply tool:
`stakeholder_check` and `stakeholder_apply`, `context_`, `scenarios_`,
`needs_`, `system_requirements_`, `decomposition_`, and `interfaces_`.
The assistant may also call `add_model_element`, `edit_activity`,
`edit_system` (spec 0063), and `rename_element`, which does what a rename in
the Edit dialog does (spec 0123). After any of these, and after an `apply`, the
explorer parses the model again: a warning that was not there before
(two elements with one name, say) is listed at the end of the tool's
result, with the instruction to tell the team and fix it (spec 0067).
A warning whose only change is its line number is not new. A warning that
a spelling is not standard SysML v2 (`actor def`, `satisfy REQ-201;`) is
listed after every such write, even when it was there before, under its
own heading, with the instruction to tell the team and not to rewrite it
unless the team asks (spec 0102). A name that breaks a naming rule is listed
after every write as well, with the suggested name and the instruction not
to rename anything unless the team agrees (spec 0121). When a new use case
needs the system and the model does not say which element it is, the tool
writes nothing and the assistant asks the team (spec 0118).
The tool list, the notes, the hand-off, the opening, and the prompt
rules are built from one list, `src/assistant/activities.py` (the
registry that spec 0020 asks for). `check` does not write. `apply` with
arguments validates them and changes the SysML files. A list that fails
validation is not written. `apply` without arguments reads the model and
updates the view and the state. The
prompt tells the model to call `apply` only after the team confirms the
list, and not when the folder already has a SysML model to edit.

**Adding, changing, removing (spec 0113, REQ-SSOT-006).** An entry passed
to an apply is added or changed, and an entry left out stays. `remove`
names the entries to take out. The report lists what was added, changed
and removed. After a reported conflict between a register and the model,
`keep` (`register` or `model`) says which one is right; the assistant asks
the team and does not choose.

Two pairs of tools share a list. `stakeholder_apply` changes the
stakeholders and keeps the needs already recorded for them.
`needs_apply` takes needs, each with its stakeholder, and refuses a need
for someone who is not on the list. In the same way
`decomposition_apply` writes the subsystems, each with its
`components` (and `unmodeled` words), and keeps the interfaces whose
ends still exist; `chunks` is refused with a pointer to `subsystems`
(spec 0069). `interfaces_apply` writes the interfaces and leaves the
subsystems as they are. `reverse` turns an interface round in place; one that
exists in the other direction is not added a second time, and `remove` needs
only the two ends when one interface fits (spec 0123). The report counts the
interfaces inside the system and to the outside. The diagram of a use case is
changed with `edit_activity`, which records the state and returns the order
after the edit, the steps that are not connected, and the checks still open;
`scenarios_apply` takes the life cycle concepts. `system_requirements_apply`
defers only a need that the team named.

The prompt lists the state of each activity in order, names the current
one, and carries the rules of every activity. It tells the model to say
which method it follows when asked, and not to claim a source the
methodology file does not give.
`add_model_element` with `element_type: stakeholder` writes a `part def`
into the existing `*Context.sysml` file (the same shape as Patient and
Surgeon), after the assistant has asked what the person does. After four
tool rounds without a final answer, the turn stops.

**Methods (spec 0027).** Where an activity has more than one method,
its check and apply tools take `method`, one of its method ids. An apply
with only `method` switches and leaves the model as it is. The
offer of such an activity names each method and its `choose` line, and
an open activity's opening names the method in use. The prompt tells the
assistant to name the methods before the first apply, to recommend the
default unless the team wants more, to use the check tool with a method
to show what a change adds, and not to invent the data a method adds. A
stakeholder list or a list of needs sent again keeps the details it
leaves out (relation, category, description, interacts; primary need,
importance, statement).

**Checking what the assistant says (spec 0029, REQ-ASSIST-021 to
REQ-ASSIST-023).**

- A reply that says something was recorded, saved, written, updated,
  removed, reversed, or otherwise changed, in a turn where no tool wrote
  anything, is sent back to the model once with "no tool wrote anything
  in this turn". If it claims it again, the reply says that nothing was
  changed. It does not quote the check (spec 0124).
- In the same way, a reply may say that an activity is done only when the
  project records it as done, and that something was renamed only when a
  rename was made in that turn. The note names what is left (spec 0123).
- Each note is shown once, such as "Updated the activity in the
  SysML model (3 times)." Text copied from the tool instructions is removed.
- A turn that wrote to the model is one Undo step. The reply buttons come
  back after a reload.
- A line in a reply that copies a tool note, such as "(Updated the model:
  Define system requirements.)", is removed. So is a line that quotes the
  check ("Note from the explorer: …"). The panel folds the real notes into
  the transcript, and the model can copy them.
- A reply that is only that status line, after a tool wrote, is replaced
  with one sentence from the tool report.
- A yes-or-no question with no replies line gets the buttons Yes and
  No, change it. Those are the buttons a reload brings back.
- The prompt lists each requirement and need id with its name. A context
  direction is from the system: out when the system sends something.
- A turn has eight rounds of tool calls. When they run out, the model is
  asked for a short answer on what changed; a tool call in that answer
  is not run. With no answer, the reply lists the changes.
- The prompt says an apply changes only the entries it is given and must
  carry every detail the team gave about them in the conversation, and
  that a change may be claimed only when a tool did it in that turn.

**Methodology file.** The prompt reads `methodology/product-development.yaml`
from this tool, not from the model folder. Hosted mode clones only the
model repo, which does not contain that file. The Docker image copies
`methodology/` to `/app/methodology`, and both local and hosted mode
resolve the file from the tool. A missing file is reported in the chat
instead of dropping the HTTP connection.

**Model writes.** When the assistant generates or updates `.sysml` files,
they go into the explorer's model folder. In hosted mode, those files,
the state in `process/*.yaml`, a register the apply removed, and the view of each activity
(`views/stakeholders.json`, `context.json`, `system-requirements.json`,
`decomposition.json`, and `interconnections.json`) when that file
exists, are committed
and pushed to the git repo (authored as the signed-in GitHub user), just
like manual View saves. The chat reply names the view that was written.
The page reloads that file and draws it, without a manual reload and
without saving the previous diagram over the file. A change that adds
no new definition, such as a new connection, still shows up. A one-off
`add_model_element` still adds the new definition to the view that is
already open. A node that already has a saved position stays there, so
the circle the context tool wrote is not moved. Drag a box to keep its
position; the next apply leaves that position in place.

**Next activity.** When an apply reports `Status: done` and the next
activity is not already done, the reply offers it, in the order of the
list: the context after the stakeholders, then the scenarios, the
needs, the system requirements, the decomposition, and the interfaces,
and a close after the interfaces. An apply that leaves the activity
open does not add that offer. Switching to a project that has no stored
transcript loads that project's opening message, so an empty project
starts on the stakeholders even when the previous project was further
along.

A scripted conversation for a greenhouse box is
[`docs/examples/e2e-walkthrough.md`](docs/examples/e2e-walkthrough.md)
(spec 0016).

**Panel assets.** `assistant_panel.js` and `assistant_panel.css` are
package data. A `pip install` of this tool (including the hosted image)
serves them at `/assistant_panel.js` and `/assistant_panel.css`. Same-origin
`fetch` sends the GitHub session cookie on its own.

**Documents.** Text files (`.txt`, `.md`, `.csv`) in the model folder are
included in the prompt, up to a size cap. PDFs are named and not parsed.
`.env` is never read into the prompt.

**Hosted mode environment variables** (add these to `render.yaml` for the
`system-explorer` service):

- `ASSISTANT_BASE_URL` — provider endpoint (e.g. `https://api.openai.com/v1`), sync: false
- `ASSISTANT_API_KEY` — provider API key, sync: false
- `ASSISTANT_MODEL` — model name (e.g. `gpt-4`), sync: false

When these are unset, the explorer runs normally and the chat panel shows
"Assistant unavailable."

**Standalone mode.** The standalone `python -m assistant` server is still
available for local testing but is not needed for normal use:

```
python -m assistant
python -m assistant say "We are starting a portable infusion pump."
```

It binds to `127.0.0.1:8201` unless `ASSISTANT_HOST` / `ASSISTANT_PORT`
say otherwise. Settings are read from the environment first, then from a
`.env` file in the current directory or the repo root (`.env.example`
lists all names). Use `SE_AUTH_USER` / `SE_AUTH_PASSWORD` for HTTP Basic
Auth on the standalone server.

