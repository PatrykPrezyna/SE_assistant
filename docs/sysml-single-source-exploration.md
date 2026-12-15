# SysML as the only source of truth: exploration

2026-12-15. Line numbers are from commit bc3d91a. No code was changed. **Tested** means run on copies of the two
projects, `methodology/example` and the infusion-pump dry run, or through the official (OMG pilot)
parser. **Assumed** means not checked. Script names without a folder are in `methodology/`, the
others in `src/system_explorer/` or `src/assistant/`.

## Recommendation

**Choose option C (YAML only for tracking the work), but do not start by deleting registers.**
Three steps come first, and the third decides whether to go on:

1. Close the gaps in what the generators write. This is worth doing under every option.
2. Build a reader that never drops a statement silently. Today's parser does: the strongest reason
   against B and C.
3. Convert stakeholders only, and continue only if that passes the gate at the end of this document.

SysML v2 itself is not the obstacle: I found a standard form for every missing field. If step 3 fails, keep
the registers with the gaps closed, and make `apply` refuse to overwrite a hand-edited file.

## 1. Where each field is today

Found by changing one register field at a time and looking for a change in the `.sysml` (tested).
**Prose** means the value is only a phrase inside a `doc`. The official parser accepts every form in
the last column unless it is marked assumed.

| Register field | In the SysML today | Standard form to use |
| --- | --- | --- |
| **Stakeholders:** name, order, category, `interacts`; need id, name, text, who states it, `primary` | Yes (stakeholder_analysis.py:1686-1711, 1764-1788) | Keep |
| `relation`, category `other` | Prose (:1676-1680) | `attribute relation : StakeRelation = StakeRelation::affected;` |
| need `importance`, `statement` | Prose (:1757-1762) | Attributes on `StakeholderNeed`, then `attribute :>> importance = 4;` |
| description, category, relation, `interacts`, when the context defined the person first | **Missing** (:1667-1668) | Always define people in `stakeholders.sysml` |
| **Context:** system, entities, interaction | Yes (context_diagram.py:643-665) | Keep |
| `purpose`, `direction` | Prose (:563-574, 689-696) | A `doc` of its own; an enum attribute on the connection (assumed) |
| `kind` of an entity that is also a stakeholder | **Missing** (:628-629) | `part surgeon : Surgeon, Person;` |
| **Requirements:** id, name, need, text, deferred needs | Yes (system_requirements.py:963-984) | Keep |
| `kind`, `metric`, `unit`, `marginal`, `ideal`, `critical` | Yes, as untyped strings (:889-926) | Typed attributes on `SystemRequirement`, then `attribute :>> kind = RequirementKind::performance;` |
| `verification`, `criterion` | Yes, as strings (:896-897) | `verification def` with the library's `VerificationMethod`; the criterion in its `objective` |
| `rationale` | Yes, as a string (:898) | `@Rationale { text = "..."; }` |
| `scenario_steps` | Yes, joined in one string (:927-932) | `dependency from HoldTemp to Deliver::'Hold Temperature';` |
| `constraint` | **Invalid SysML**: `constraint` is a keyword (:899) | A requirement of its own, linked with `#derivation connection` |
| `deferred_steps`, `deferred_constraints` | **Missing** (:335-338) | `comment DeferredStep1 about <step> /* ... */` |
| `issues`, `analysis`, `reviews` | **Missing** (:335-338) | Resolved issue: `@Issue`. The rest is tracking; `@StatusInfo` could hold a review (decision 1) |
| **Life cycle:** skipped stages, usability, constraints and source, operational concept | **Missing**, all of it (FEATURES.md:2048) | `comment ... about`; each constraint a requirement with a `source`. Stage-to-use-case link: metadata on the use case (assumed) |
| **Architecture:** subsystems, components, description, requirements, internal interfaces | Yes (system_architecture.py:999-1027) | Keep |
| interface `kind`, `incidental`; components given only as words | Prose (:925-934, 961) | `connection c : SignalInterface connect a to b { ... }`; a `comment` in the part def |
| **interfaces to things outside the system**; `context: none` | **Missing** (:1017; :806-811) | `part def PumpInContext :> SystemContext { part :>> system : PumpArchitecture; connection c connect surgeon to system.panel; }`; a `comment` |
| **Benchmark:** product, description; `lesson` | Yes; lesson is prose (competitive_benchmarking.py:381-387) | A string attribute (assumed) |

Status, method in use, exit results and hints only track work. They are already in separate
`*_state.yaml` files (system_requirements.py:1070-1117).

Deleting the YAML today would lose the `kind` of 4 of 7 context entities in Smart Bread Maker and of
4 of 12 in Vaccum Cleaner, and 6 of Vaccum Cleaner's 11 interfaces (tested).

## 2. Who reads and writes the registers

- **Chat tools** write all six, then run the script (tools.py:858-868). Most take the *whole* list, so
  an entry left out is removed (tools.py:334-345).
- **Exit rules** work on lists in memory, not on files (stakeholder_analysis.py:1398;
  system_architecture.py:814). They do not change if a reader returns the same lists.
- **Later Activities** read `stakeholders.yaml` the most: context (context_diagram.py:346), scenarios
  (operational_scenarios.py:268-342), requirements (system_requirements.py:370, 585), architecture
  (system_architecture.py:331), benchmark (competitive_benchmarking.py:267). Architecture and
  scenarios also read `context.yaml` (:278; :484), and requirements read the life cycle register
  (:585). Two already read SysML instead: requirements read the needs (:384-426) and architecture
  reads the requirement ids (:298-309).
- **Diagram edits** change the register and run the script again (stakeholder_edit.py:242-268;
  context_edit.py:163-171).
- **Rename** edits every register that has the name, then regenerates (element_edit.py:336-381). It
  becomes simpler without registers.
- **Undo** restores whole files and does not depend on registers (model_edit.py:121-173).

## 3. Can the parser read back and edit safely?

**Reading text the tool wrote: yes.** A prototype rebuilt the stakeholder register from the `.sysml`
with no differences in four models. In a fifth, with every field filled, one quote gained a full stop
(tested). That the other five registers read back as well is assumed.

**Reading text a person wrote: no.** All of these are standard, and the explorer gives no warning
(tested; patterns at app.py:284-293):

- `part def Nurse specializes Customer;` makes the nurse disappear. Only `:>` is read.
- `part surgeon : Surgeon, Person;` makes the part disappear.
- `comment Note /* ... */` without `about` also removes the statement after it.
- A connection to an inherited part is not drawn (app.py:1383-1385).

**Editing in place: partly.** The existing description and rename edits keep comments, order and
unknown statements (system_element.py:218-252, 284-316; tested). But nodes have no file or position
(app.py:889-900), editing a description deletes a `relation` stored in the same `doc`, and on Windows
the edit rewrites every line ending (element_edit.py:293; tested).

**Needed:** a reader that keeps every statement with its position, including those it does not
understand; edits that replace only the affected text; and a refusal, naming the line, when a
declaration to be edited contains something unknown. The official parser cannot do this job in hosted
mode, because the image has no Java (Dockerfile:4-8).

## 4. Same list, same text; tests; existing projects

The guarantee holds today: a second run gives identical text (tested). With edits in place, the text
also depends on what was there before. Three checks replace the guarantee: a list written to an empty
project gives today's text; applying an unchanged list changes no bytes; and reading back what was
written gives the same list. The six `test_apply_reproduces_the_example...` tests can stay for the
first check. Of 811 tests, 114 mention a register (text search); I did not check how many must change.

Projects must be converted when they are next opened or applied, because each can have its own
repository (spec 0095). The rename of the needs file is a precedent (stakeholder_analysis.py:1038-1066).
Register and model already disagree: in three of the four folders, regenerating changes the `.sysml`
(tested). In Smart Bread Maker, only the register has a verification method for REQ-1 and REQ-2.
Conversion must show such differences to the team and not choose a side.

## Options compared

| | A: keep registers | B: no YAML at all | C: YAML only for tracking |
| --- | --- | --- | --- |
| Principle 1 (ARCHITECTURE.md:9) | Broken | Met | Met |
| Hand edits | Lost on the next apply (tested) | Survive, with the new reader | Survive, with the new reader |
| Same list, same text | Yes | Only for new files | Only for new files |
| Work | Small: close the gaps | Largest | Large: reader, six registers, conversion |
| **Why it would fail** | Two records that already disagree | The method in use is a choice, not computable from the model (stakeholder_analysis.py:620-641). It would put project management in the system model | One statement the reader misses looks like a deleted entry |

## Main risks

1. **A missed statement becomes lost data.** If a stakeholder is not read, the chat does not see it, and the
   next whole-list apply deletes it or adds it twice. So tools also need add, change and remove
   actions, and must report each removal.
2. **The `// Generated` header has a second job.** A new use case goes to the first file without it
   (activity_edit.py:1536-1547). Removing headers would send use cases into, for example,
   `architecture.sysml`. That rule must change first.
3. **The new forms are standard, but the names are ours.** Other tools will show `StakeRelation`
   without knowing its meaning, and our explorer must learn the forms or diagrams lose elements.
4. **It reverses two decisions:** that the life cycle register is only a working record (spec 0076),
   and that rationale lives in sidecar files (ARCHITECTURE.md:10-12).

## Migration, starting with stakeholders

1. **Close the gaps.** Write the forms in section 1 while the registers still lead. Run the official
   parser on an example with every field filled.
2. **Build the reader and editor**, and only compare: read stakeholders and needs from the `.sysml`,
   report differences from the register, and let the register still lead.
3. **Switch stakeholders.** Change the use-case file rule (risk 2). On the first apply, show
   differences, write the agreed result, and remove the header and `stakeholders.yaml`. Git keeps the
   old file. Point the chat, the Stakeholders view, rename and the five later readers to the new reader.
4. **Gate.** Continue only if all projects read back with no differences; an unchanged apply changes
   no bytes; a set of hand-edited files (comments, new order, `specializes`, unknown statements) is
   either kept or refused, never changed silently; and the official parser accepts the results.
5. **Then** context, requirements, architecture, benchmark, and last life cycle (most missing fields).

## Decisions for the team

1. Does a stakeholder's agreement to the requirements belong in the model? This document assumes not,
   so deleting the YAML would delete the record of who agreed.
2. Should the life cycle concepts move into the model, against spec 0076?
