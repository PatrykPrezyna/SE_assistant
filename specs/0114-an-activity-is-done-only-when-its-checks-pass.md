# Spec 0114: An activity is done only when its checks pass

**Status:** Implemented
**Date:** 2026-12-15

## Problem

The chat could call an activity done while an exit check was still open.
Decompose the system finished while some system requirements were
satisfied by nothing, because that gap was only a note. A stakeholder
whose category was still unset was counted as someone who needs a need,
so the internal team kept Define stakeholder needs open.

## Decision

- Only the exit checks mark an activity done. The assistant may ask the
  team to finish. When the team does, and a check is open, the tool
  report starts with "Completion refused", names each open check, and
  leaves the status open.
- A reply that says an activity is done, or that an element is now in
  the model, is kept to the tool report of that turn.
- Decompose the system adds `each-requirement-satisfied`: every system
  requirement is satisfied by at least one subsystem or component. No
  requirements means there is nothing left unsatisfied. A subsystem that
  covers nothing stays a note. A missing power part or communication
  part is never a check.
- Define the interfaces already requires every external interaction to
  be carried by a subsystem or component. That check is unchanged.
- The Overview lists the open checks under an activity that is not done.
  The same list is shown on the activity's view.
- Guiding questions asks the category (customer, internal, regulatory,
  or other). A stakeholder with no category is not internal. The needs
  report says so and asks for a need. An internal stakeholder is not
  asked for a need. Category is not itself an exit rule.
