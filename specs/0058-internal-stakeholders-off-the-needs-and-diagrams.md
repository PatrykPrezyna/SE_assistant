# Spec 0058: Internal stakeholders stay off the needs and the diagrams

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ACTV-002, REQ-ACTV-019, REQ-VIEW-020, REQ-ACTV-023.

## Problem

Identify stakeholders lets the team tag a stakeholder `internal`: a role
inside the team that develops the product, such as the product manager or
the engineers. Define stakeholder needs then asked every stakeholder on
the list for a need, the team members included, and stayed open until
each of them had one. The Stakeholders view and the Traceability view
drew the team members and the `InternalStakeholder` category beside the
users and the customer. The team does not want to elicit its own needs
here, and does not want its own roles on those diagrams. The context
already leaves them out (the assistant's context rules); an organisational view for
them is a later activity.

## Behavior

- Define stakeholder needs does not ask the internal stakeholders
  (category `internal`) for needs. The exit rule `each-has-need` counts
  only the other stakeholders; it is met when at least one stakeholder
  is not internal and each of those has a need. The report marks an
  internal stakeholder "internal, no needs asked".
- `needs_apply` refuses a need for an internal stakeholder and says why.
- The Stakeholders view written by either stakeholder activity leaves
  out the internal stakeholders, any need of theirs, and the
  `InternalStakeholder` category. Saved positions of the rest are kept.
- The Traceability view, and the Overview counts worked out from it,
  leave out every stakeholder that specializes `InternalStakeholder`,
  and a need whose only stakeholders are internal.
- The assistant does not offer internal stakeholders as lanes of an
  operational scenario, as it already does not put them on the context.
- The register and `stakeholders.sysml` keep the internal stakeholders:
  the list is unchanged, only the needs and the diagrams skip them.

## Tests

- `StakeholderAnalysisTests.test_internal_stakeholders_need_no_need`
- `StakeholderAnalysisTests.test_stakeholder_view_leaves_out_internal_stakeholders`
- `TraceabilityTests.test_internal_stakeholders_are_left_out`
- `AssistantTests.test_needs_apply_refuses_a_need_of_an_internal_stakeholder`
