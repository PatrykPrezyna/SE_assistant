# Spec 0067: The assistant sees what its writes break

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ACTV-027.

## Problem

Looking back at the Vaccum Cleaner project (the chat transcript was not
kept; the register, the state files and git history show the steps):

1. The first decomposition had four chunks, with VacuumMotor, Camera,
   and the rest as `elements`: text in each chunk's doc. The tool had no
   way to put an element under its chunk. Asked to show the elements,
   the assistant listed each one as a chunk too, and got 17 boxes side
   by side. Spec 0066 makes such an element a part of its chunk.
2. One of them was `RemoteSupport`, the name of need NEED-6. The register
   check refused only a chunk named like a part def elsewhere, so it
   passed. The explorer then had two elements called RemoteSupport, and
   the requirement derived from NEED-6 resolved to the chunk. The
   explorer warned, but the assistant never saw the warning, and the
   team did not either.
3. The page saved its old copy of the view over the regenerated one
   (spec 0065).

## Behavior

- Decompose the system refuses a chunk name that is the name of any
  definition or requirement (a need, a system requirement, a use case,
  a stakeholder) in a file the tool does not write. The error suggests
  `<Name>Module`. Nothing is written.
- The decomposition rules tell the assistant that a chunk name is new in
  the model, and to propose another word when the team's is taken.
- After a tool that writes (`*_apply`, `add_model_element`,
  `edit_activity`, `edit_system`) the explorer parses the model again.
  A warning that was not there before the call is added to the tool's
  result, with the instruction to tell the team and fix it. This covers
  any clash, whichever activity makes it.

The Vaccum Cleaner chunk was renamed to `RemoteSupportModule`; the
model has no warnings, and RemoteTroubleshooting derives from the need
again.

## Tests

- `SystemArchitectureTests.test_a_chunk_cannot_take_the_name_of_a_need`
- `ProjectSystemTests.test_a_write_that_makes_a_warning_tells_the_assistant`
