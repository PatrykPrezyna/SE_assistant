# Spec 0032: Stakeholder edges follow the SysML v2 notation

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-VIEW-016.

## Problem

A `stakeholder surgeon : Surgeon;` feature on a requirement was drawn as
a dashed clay line with an open arrowhead, labeled with the role name
("surgeon") and "stakeholder of" in the legend. Dashed open arrows are
how the Explorer draws dependencies (satisfy, verify, derive, refine,
trace). A stakeholder is not a dependency.

In the SysML v2.0 specification (formal/2026-03-02) the requirement owns
a stakeholder parameter:

- Textual keyword `stakeholder` (clause 7.20). The metaclass is
  `StakeholderMembership`, a `ParameterMembership` that makes a
  `PartUsage` a `stakeholderParameter` of the requirement (8.3.21.12).
- In the graphical notation (8.2.3) the requirement either lists it in a
  `stakeholders` compartment, or a `distinguished-parameter-link` joins
  the requirement to a stakeholder symbol labeled «stakeholder». The
  keyword is on the stakeholder symbol, not on the line.

## Behavior

- A stakeholder edge is a solid clay line with no arrowhead.
- Its label is «stakeholder». When the role name differs from the type
  name (ignoring case), the label is «stakeholder» followed by the role,
  e.g. «stakeholder» backup. The Explorer puts the keyword on the line
  because the far end is the `part def`, which other views draw too
  (NOTATION.md N13).
- The legend row reads "«stakeholder» of requirement".
- When the label shows is unchanged: always on a traceability view,
  elsewhere only with edge labels on.
- The model is unchanged. The edge kind stays `stakeholder` and its
  `label` stays the role name.

## Tests

- `NotationProfileTests.test_stakeholder_edge_is_an_undirected_keyword_line`
- `NotationProfileTests.test_stakeholder_edge_label_names_the_role_only_when_it_differs`
- `TraceLinkParserTests.test_stakeholder_feature_and_derivation_dependency`
  (the model label stays the role name)
