# Spec 0069: Subsystems and components

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ACTV-028 (and the wording of REQ-ACTV-008, 009, 026,
027).

## Problem

The architecture register used Ulrich and Eppinger's words: `chunks`,
each with `elements`. In the explorer, the chat, and the generated SysML
those words confused people. Worse, "element" meant two things: a line
of text in a chunk's doc, and (since spec 0066) another chunk listed
under it. To place a part under its parent, the assistant had to list
it twice: once as a chunk of its own, and once by name in the parent's
`elements`. In the Vaccum Cleaner project it listed elements only as
chunks, and they ended up side by side under the system (spec 0067).

## Behavior

- **The words.** A *subsystem* is a part of the system itself; a
  *component* is a part of a subsystem, or of another component. The
  methodology, the activity texts, the reports, the SysML comments, the
  explorer, and the assistant's tools and rules use these words. The
  method's own term (*chunks*) is named once, in the method text.
- **The register.** `architecture.yaml` lists `subsystems`. Each has a
  `name`, a `description`, and optional `requirements` and `components`.
  A component written like a subsystem (a mapping with a `name`, a
  `description`, and optional `requirements` and `components`) is a part
  of the subsystem that lists it. A component written as words only
  ("a thermostat") goes into the subsystem's text as "Components not
  modeled yet". A part is written once, where it belongs.
- **The state file.** `decomposition_state.yaml` records the
  `subsystems` as a tree, each with its `components`.
- **Exit rules.** Renamed `has-subsystems`, `each-part-described`,
  `each-subsystem-connected`, and `each-context-interaction-assigned`.
  A subsystem counts as connected when it or one of its components has
  an interface. The method id `schematic-and-chunks` is kept so that
  saved progress still matches; its name is "Schematic and subsystems".
- **Old registers.** A register with `chunks:` (each with `elements:`)
  is still read, as spec 0066 describes. A register with both keys is
  malformed: no SysML is written.
- **The assistant.** `decomposition_apply` takes `subsystems`, each with
  `components` (`name`, `description`, `requirements`) and `unmodeled`
  words. A call with `chunks` writes nothing and answers "Rejected: pass
  subsystems, each with its components. chunks is the old name and is
  not read." `interfaces_apply` reads either register form.

## Not changed

Earlier specs, the dry-run snapshots under `docs/examples`, and test
names keep the word "chunk": they record what was built then. Internal
variable names in `methodology/system_architecture.py` keep it too; its
header says so.

## Data

The example (`methodology/example`) and the Vaccum Cleaner project were
converted to the new register and regenerated.
