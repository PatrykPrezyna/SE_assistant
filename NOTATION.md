# Notation profile

This file is the graphical notation of the Explorer
([`viewer.html`](src/system_explorer/viewer.html)). The textual model stays
standard SysML v2: none of these rules change `.sysml`.

Each rule has a stable id. **Standard** is the textbook drawing. **Explorer**
is what the page draws. **Model** is always unchanged. **Override** is a
Display option saved on the View, or **fixed** (the page always draws it
this way).

A change to one of these drawings updates this file and
`NotationProfileTests` in the same change.

Naming style (UpperCamelCase definitions, lowerCamelCase usages, a single
usage named after its definition) is a model-text rule. It belongs to the
convention linter in [ARCHITECTURE.md](ARCHITECTURE.md), not to this profile.

## N1 — Kind keywords

**Standard.** A node header carries a kind keyword, such as «part def» or
«requirement».

**Explorer.** The header shows the name. The keyword line appears only when
the View turns it on.

**Model.** Unchanged.

**Override.** Display option `keywords` (default off).

## N2 — Part usages match part definitions

**Standard.** A usage box is distinguished from its definition box.

**Explorer.** A `part` usage uses the same white fill and the same uncolored
tree dot as a `part def`. Other non-def kinds can still take a tint.

**Model.** Unchanged. The element is still a usage.

**Override.** Fixed.

## N3 — Usage headers show the role name

**Standard.** A usage is labeled `role : Type`, for example
`inputTempSensor : Thermistor`.

**Explorer.** The header shows the role name (`inputTempSensor`). The type
stays in the model as `usageType` and on the typing edge (N6, **has type**).
A parts-compartment line inside a definition still shows `role : Type`.

**Model.** Unchanged.

**Override.** Fixed.

## N4 — A single part usage that repeats its definition is hidden

**Standard.** `part battery : Battery` and `part def Battery` are two
elements, and both can appear.

**Explorer.** A part usage is omitted from the element tree when it is the
only part usage of its part def in the whole model, has the same name as the
def (ignoring case), and has no short id, attribute, part, or `doc` of its
own. When both are members of the View, only the definition is drawn.
`part mainPump : Pump`, or a `pump` that sets its own `rate`, stays visible
(spec 0108). A type with several usages (two Thermistors) keeps every usage.

**Model.** Unchanged. Both elements remain in the model.

**Override.** Fixed.

## N5 — Edge labels

**Standard.** Composition edges carry a role name, and satisfy edges carry
a «satisfy» label.

**Explorer.** Those labels are shown unless the View turns them off. A
legend (N6) explains the arrow styles. Connector labels (which connection, which ports), flow guards
(yes/no after a decide), and state-transition labels (the accepted
event) stay on the line. On the context view, connectors carry no label
(spec 0034). On the decomposition view, connectors are not drawn
(spec 0035), and no line carries a label, whatever the Display option
says (spec 0073).

**Model.** Unchanged. Edge kinds in the model JSON stay
`specialization`, `typing`, `satisfy`, and the rest.

**Override.** Display option `edgeLabels` (default on). Connector, flow,
and state-transition labels are fixed on.

## N6 — Legend wording and satisfy color

**Standard.** The legend names the relationship: specialization (`A :> B`),
composition (`part def A { part x : B; }`), typed by (`part x : Def`).

**Explorer.** The legend uses plain wording for the three relationships a
non-modeler meets first. The model edge kind is unchanged.

| Model edge kind | Textbook relationship | Legend text |
|-----------------|----------------------|-------------|
| `specialization` | specialization (`A :> B`) | kind of |
| `composition` | composition (`part def A { part x : B; }`) | consists of |
| `typing` | typed by (`part x : Def`) | has type |

Satisfy edges are dark yellow, so they stay distinct from typing edges
(both dashed, open arrow) while labels are off (N5).

**Model.** Unchanged.

**Override.** Fixed.

## N7 — Package paths and documentation on the node

**Standard.** A node may show its package and its documentation body.

**Explorer.** The package line is off and the documentation body is on.
A documentation *link* still uses the marker and the context menu. The
detail sheet still shows the `doc` body.

**Model.** Unchanged. `doc` bodies are kept (N12).

**Override.** Display options `packages` (default off) and `docsOnNode`
(default on).

## N8 — Actors and use cases

**Standard.** Actors are stick figures and use cases are ellipses.

**Explorer.** Both are boxes: actors pale purple, use cases pale green.
They join any View, like any other node. The purple tint goes only to an
`actor def` node, which is not standard (spec 0102). A part def used as
`actor x : X;` in a use case, the standard spelling, is drawn as a part
def.

**Model.** Unchanged.

**Override.** Fixed.

## N9 — Attribute and parts compartments

**Standard.** Compartments are part of the node.

**Explorer.** The attribute compartment is shown and the parts compartment
is hidden; each View can change either. Attribute redefinitions nested under a part follow
*attributes*, and hide when *parts* is off. In Standard mode a
stakeholder's `interacts : Boolean = true` is shown as `interacts: yes`, and
`false` as `interacts: no` (spec 0110).

**Model.** Unchanged.

**Override.** Display options `attrs` (default on) and `parts` (default
off). Expert mode shows the `interacts` line as SysML.

## N10 — Activity Views

**Standard.** SysML v2 has no `activity` keyword. A process is an action
usage owned by a use case (or by another action). Who does a step is
`perform` inside that person's part. Order is `first`/`then`. `fork`,
`join`, `decide`, and `merge` are control nodes. An item handed on is
`flow`; the Explorer reads it and keeps it on edit but does not draw it
(spec 0031).

**Explorer.** Opening a use case draws that process as swimlanes, one
column per actor. The older `perform action` block is still drawn the
same way. It is standard SysML v2 (the official parser accepts it), so it
does not warn; see spec 0102. The diagram is an Explorer View; see
[FEATURES.md](FEATURES.md).

**Model.** Edits from the activity bar and from the chat write the
standard forms into the `.sysml` files. The older `perform action` blocks
are left as they are until someone edits that activity. That edit
rewrites only that block, and a `subject` or `ref part` lane keeps its
keyword. The explorer never rewrites a model on its own. `actor def`, an
unquoted hyphenated reference, and the other spellings listed in
FEATURES.md, Dialect notes, are read and drawn, and each one is a
validation warning that gives the standard spelling.

**Override.** Fixed.

## N11 — Rendered subset

**Standard.** A conforming tool draws every construct in the model.

**Explorer.** The page draws the subset this tool parses. A statement whose
first word is a known keyword the tool does not draw (`constraint`,
`state def`, `view`, and the others listed with them in the parser) is not
drawn and gives no warning. The header says how many statements no view
shows, also while a view is open, and lists them by file with the line and
the first word (spec 0119). An element with a quoted name that contains a
space is in that list too. What the list leaves out, such as an `import`, is
in FEATURES.md, Validation. A `state Name { }` block that contains nested states is
drawn as state nodes and transition edges (see FEATURES.md, Projects). An unknown first word produces a validation warning
(`unrecognized statement`).

**Model.** Unchanged. Skipped statements remain in the `.sysml` files.

**Override.** Fixed.

## N12 — Comments and doc bodies

**Standard.** Comments and documentation are both part of the text.

**Explorer.** `//` and `/* */` comments are stripped before parsing. A
`doc /* ... */` body is kept and can be shown on the node (N7).

**Model.** The files on disk keep their comments. Stripping happens in the
parser.

**Override.** Fixed. Showing a kept `doc` body on an Explorer node is N7.

## N13 — Stakeholder parameters

**Standard.** A requirement's `stakeholder` parameter
(`StakeholderMembership`, SysML v2.0 8.3.21.12) is listed in a
`stakeholders` compartment, or a `distinguished-parameter-link` joins the
requirement to a stakeholder symbol labeled «stakeholder» (8.2.3). The
link is not a dependency.

**Explorer.** A solid clay line with no arrowhead from the requirement to
the stakeholder's `part def`. The «stakeholder» keyword is on the line,
not on the node, because the same `part def` is drawn in other views. The
role name follows the keyword only when it differs from the type name,
ignoring case. The legend row is "«stakeholder» of requirement".

**Model.** Unchanged. The edge kind is `stakeholder` and its `label` is
the role name.

**Override.** Fixed. When the label shows follows N5, except that a
traceability view always shows it.

## N14 — Names in words

**Standard.** A node shows the name as it is declared, such as
`MotorCutOffAt25KmH`.

**Explorer.** In Standard mode a CamelCase name is shown as words: "Motor
cut off at 25 km/h". Acronyms and units are kept. A one-word name, and a
name that already has a space, is shown as written. The element tree and
the edit dialog keep the identifier (spec 0100).

**Model.** Unchanged. The file keeps the identifier.

**Override.** Expert mode shows the identifier. It is a mode of the open
page, not an option saved on the View.

## Implementation notes

These are the code sites behind the fixed rules. The rules above stay
normative; this appendix is only where to edit them.

- **N2.** In [`viewer.html`](src/system_explorer/viewer.html), drop the
  `&& d.kind !== "part"` / `&& kind !== "part"` guards in `createNodeEl`
  and `treeDotClass` so parts get `.usage` / `k-usage` again.
- **N3.** In `buildNodeContent`, append
  `+ (d.usageType ? " : " + d.usageType : "")` to the name line again.
- **N4.** Remove `singletonPartUsages` filtering in `filterTreeNodes`,
  and `suppressedSingletonUsages` in `buildBddNodesEdges`. What counts as
  repeating the definition is `usageRepeatsDef`.
- **N6.** Labels live in `LEGEND_LABELS`. Textbook wording is
  `specialization: "specialization (is a)"`, `composition: "composition"`
  and `typing: "typed by"`.
  Update `test_legend_lists_only_visible_edge_kinds`, which checks the
  typing row text, and `NotationProfileTests`.
- **N13.** In [`viewer.html`](src/system_explorer/viewer.html), the label
  comes from `stakeholderEdgeLabel`; the line style is the
  `.edge.stakeholder line.wire` rule. Update
  `NotationProfileTests.test_stakeholder_edge_is_an_undirected_keyword_line`.
- **N14.** `shownName` and `readableWords`. Update `ReadableNameTests`.
