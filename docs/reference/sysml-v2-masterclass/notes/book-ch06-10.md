# Book notes: Chapters 6–10

Condensed study notes from *SysML v2 Masterclass* (private O'Reilly extract
in `book-text/ch6.c.txt`–`ch10.c.txt`). Private reference only. Some code
lines were re-wrapped by `pdftotext`; prefer `repo/ch6`–`ch10` for exact
examples. Chapter 6 (organization by size) is covered in more depth than
7–10, as requested.

---

## Chapter 6 — Model Organization, Structure, and Information Overview

After functionality (ch4–5), this chapter turns to structure: how to
*organize* a model, then a first pass over items, attributes, parts,
occurrences, and information.

### Key organizational principle

"Group elements together in the same package when they are tightly coupled
in use or structure. Group elements in separate packages when they are
loosely coupled in usage or structure." (`ch6.c.txt` ~332–334)

### Organization by model size

**Toy models** (early / instructional; 1–2 engineers): 1–10 views, 1–10 part
defs or usages, 1–3 state machines (<5 states each), 1–5 action-flow views
(<10 actions each). "Use a single package or a small set of peer packages"
— a *flat* layout. Deep hierarchies are "unnecessary and even
counterproductive." Still use clear naming and coherent grouping.
(`ch6.c.txt` ~339–363)

**Small models** (1–5 engineers): 10–30 views, fewer than 30 part
definitions, 3–5 use cases, 3–8 subsystems, fewer than five state machines.
Recommended: a package per use case (if it has its own structure/behavior),
and/or a package structure that *mirrors architectural decomposition*
(one package per subsystem).

"An alternate, but less recommended, approach organizes the model according
to SysML's modeling pillars" (functionality / structure / behavior /
parametrics). Pillar-based packaging "tends to scatter information related
to a specific system feature or capability across multiple packages" and
"violates the organizational principle that tightly coupled elements should
be grouped together. Behavior … should usually remain close to the
structural elements that provide its context." (`ch6.c.txt` ~365–402)

This is directly relevant to SE_assistant: do not force a
requirements/structure/behavior split if a capability’s actions and parts
belong together. A context package plus a use-case package is closer to the
book’s small-model advice.

**Large models** (5–20 engineers): 30–100 diagrams, 3–20 use cases, 8–20
subsystems, 10+ state machines and action defs. Use a *canonical systems
engineering model organization*: decompose by subject area (domain,
subsystem, or capability); well-defined package interfaces; layered
hierarchy (context / logical / physical); careful imports (no cycles).
Figure 6.2 shows a browser view of this canonical layout; a Capabilities
package holds what the system does, with subpackages to further organize
requirements. (`ch6.c.txt` ~404–427, 474–488)

**Huge models** (20+ engineers, systems of systems): 100+ diagrams, 200+
part defs, 30+ state machines, 60+ action defs. Use a *federated* model:
semantically cohesive submodels, possibly in separate repositories. In
Cameo this is File > Use Project (used projects are referenced, not edited
in place). Define ownership, shared libraries, and access control.
(`ch6.c.txt` ~429–458)

SE_assistant projects today are toy-to-small. Default to a flat or
architecture-mirroring package layout; do not invent a huge-model
federation until it is needed.

### Structure / information overview

The rest of the chapter surveys items vs parts vs attributes (see ch3),
item flows, nested attributes, and concerns with stakeholders (the
ventilator example `repo/ch6/ReqConcernUCExamplePkg.sysml`). Flows:

```sysml
        flow controlFlow : ControlSignal from controller.signalOut to actuator.signalIn;
```

(`repo/ch6/ItemFlowPkg.sysml`). `ch6/illegalStuff.sysml` is a cautionary
example, not a template.

---

## Chapter 7 — Data and Information

Topics: datatypes, quantity kinds, units, metadata, data schemas, sequences
and collections. (`ch7.c.txt` ~18–24)

A datatype "defines the characteristics and constraints for values that
model elements can possess." Quantity kinds and units come from ISQ / SI
(ISO/IEC 80000), imported as in chapter 3. Metadata is developed further
here (reusable tags such as review status). Sequences and collections have
library operations (see `repo/ch7/SequencesAndCollectionsPkg.sysml`).

For SE_assistant: when a requirement or attribute has a physical quantity,
prefer typed values with units (`SpeedValue`, `['mi/h']`, `[kg]`) over bare
`Real`, and `public import SI::*;` / `ISQ::*;` when needed.

---

## Chapter 8 — Parts and Part Definitions 1: Features

Three complementary perspectives (Table 8.1, `ch8.c.txt` ~18–49):

| Perspective | Focus | Purpose |
|---|---|---|
| Definition-based | What kinds of things exist? | Reusable architectural types |
| Usage-based | How are those things arranged? | Roles and composition |
| Instance-based | What specifically exists? | Unique, identifiable real-world things |

Alignment: Definition (kind) → Usage (role) → Individual (unique instance).

The chapter then covers defining/using parts; features of parts (attributes,
items, flows, actions, states, constraints); and ports (including
conjugation `~`). Key examples already curated: `repo/ch8/VehicleDefPkg.sysml`,
`VehicleUsagePkg.sysml`, `ConjugatedBidirectionalPorts.sysml`,
`AsBuiltFuelSystem.sysml` (individuals). "Variants" in
`VehicleRequirements.sysml` are ordinary specializations, not a `variant`
keyword.

---

## Chapter 9 — Parts and Part Definitions 2: Relations

Relations among parts (`ch9.c.txt` TOC-like list ~15–23):

- **Specialization** (`:>`) — a more specific kind
- **Redefinition** (`:>>` / `redefines`) — replace a inherited feature
- **Subsetting** — a feature is a subset of another
- **Dependency** — change impact
- **Allocation** — `allocate <behavior> to <part>` (`repo/ch8` and
  `repo/ch9/AllocationExample.sysml`)
- **Connection** — `connect` / `bind` / typed `connection`
- **Interface** — `interface def` with `end`, `flow`, `bind`
- **Composite interface** — nested ports/interfaces
  (`repo/ch9/DecomposedInterfaceExample.sysml`)

Facets / disciplines metadata appear as a way to tag parts by engineering
discipline (`@ facet { :>> discipline = DisciplineKind::Electronics; }`).

For SE_assistant: ports, connections, allocations, and interface contracts
are the next structural views after context and parts.

---

## Chapter 10 — Occurrences, Individuals, and Temporal Modeling

Topics include the definition–usage–individual distinction, temporal extent
of occurrences, and modeling time (`ch10.c.txt` ~16–19).

- **Occurrences** have temporal extent (they happen).
- **Individuals** (`individual part def`) represent unique real-world
  things (as-built / as-operated), vs types and roles.
- **Timeslices** and **snapshots** slice an occurrence in time
  (`repo/ch10/TemporalSlicesAndShots.sysml`).
- Clocks and `accept after` (developed further in ch12) appear here
  (`TimeValuesExample`, `clocksExample`).

Medical and mission examples: pacemaker, anesthesia information model,
mission threads, drone structure. This is advanced material; leave
timeslices/snapshots until core views are solid.

---

## Pointers

- `book-text/ch6.c.txt`–`ch10.c.txt`
- Examples: `examples/ch6/`, `ch8/` and `repo/ch6`–`ch10`
- Actions that *use* this structure: `notes/book-ch11-14.md`
