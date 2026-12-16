# Spec 0121: Check all names

**Status:** Implemented
**Date:** 2026-12-16

Requirements: REQ-VAL-007.

## Problem

The Activity tools refuse a name that is not UpperCamelCase. Nobody checks a
name that was written by hand or in the activity editor.

## Rules

1. A definition, a use case, and a requirement are UpperCamelCase.
2. A part usage is lowerCamelCase.
3. A name contains no spaces.
4. The only usage of a part definition is named after that definition
   (`part battery : Battery`).

## Decision

- The check reads the statements of every `.sysml` file, not the nodes, so a
  name the parser cannot draw is checked too.
- Each finding is a validation warning: file, line, the rule, and a name
  that follows it. So it is on the page, in `--check` (which then exits
  nonzero), and in the result of an assistant write. Nothing is renamed.
- The assistant is told to tell the team, and not to rename unless the team
  agrees. A name found before the write is listed as well.
- A name warning never makes the page refuse or undo an edit.

- The Activity tools follow the rules too. The context tool wrote
  `part system : HeatPump`, often the only usage of `HeatPump`. A new context
  has `part heatPump : HeatPump`. A context that says `part system` keeps it.

### What the rules apply to

- **A step of an activity is exempt from rule 3**: `action 'Set Temperature'`,
  its control nodes, and the references to them. A step name is the label on
  the diagram, typed as words, and the activity editor writes it in quotes.
  The thesis states the rule for definitions and parts only.
- A redefinition (`:>> x`) takes its name from elsewhere. A short id
  (`<'REQ-1'>`) is an id. Neither is checked.
- Rule 1 does not apply to `satisfy requirement x`, `verify requirement x`
  or `include use case x`, which refer to an element.
- Rule 4 counts every usage typed by the definition: `part`, `ref part`,
  `actor`, `subject`, `stakeholder`, and a redefinition. It reports only a
  `part`. Capitals are not compared, so `usbPort : USBPort` passes. With
  several types (`part surgeon : Surgeon, Person`) one match is enough.
- When two definitions share a name, rule 4 is not applied to them.

## Tests

`NameCheckTests`, `NameWarningDomTests`.
