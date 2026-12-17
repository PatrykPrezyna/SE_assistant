# Spec 0078: Reviewed and agreed requirements, the third method of the system requirements

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-ACTV-032 (and REQ-ACTV-001).

## Summary

The second of the two methods of spec 0077, option B of 10 December 2026.
It covers the analysis and the agreement tasks of CA06:
- for the stakeholder needs: INCOSE-036 and -039 to -041 (handbook
  pp. 109-110);
- for the system requirements: INCOSE-055 and -057 to -059 (p. 114).

With it, the guided activity carries out all 18 tasks of CA06.

## The method

`agreed`, "Reviewed and agreed requirements", `extends: specified`. The
steps are the tool's own.

| Step | Tasks |
| --- | --- |
| Analyse the needs and the requirements as two sets (complete, consistent, feasible, right level). The tool's hints and duplicate check help; the team writes what it found | INCOSE-036, -055 |
| Go through the needs and their requirements with each stakeholder who has a need | INCOSE-039, -057 |
| Record each issue (conflict, unclear, not feasible) and its resolution | INCOSE-040, -058 |
| Record that each stakeholder agrees; then set a baseline on the Overview (spec 0049) | INCOSE-041, -059 |

The baseline is a suggestion, not an exit rule: handing items to
configuration management is excluded (EC2).

## The register

**Since specs 0113 and 0122** there is no register. The analysis, the resolved
issues and the reviews are in `system_requirements.sysml`, and the System
requirements view shows them. Only the open issues are in
`process/system_requirements_review.yaml`.

Three new parts of `process/system_requirements.yaml`:
- `analysis`, a paragraph;
- `issues`, each with `text`, the `requirements` it concerns (optional) and
  a `resolution`;
- `reviews`, each with `stakeholder`, `agreed` (true or false), `date` and
  `notes` (optional).

A review of someone who has no need in the stakeholder register, two
reviews of one stakeholder, or an issue that names a requirement not in the
register is an error.

**Exit rules added:**
- `sets-analysed`: the analysis is written, and no two requirements have
  the same text;
- `no-open-issue`;
- `each-stakeholder-agreed`: every stakeholder who has a need has a review
  with `agreed: true`.

The state gets `issues` (open, resolved) and `agreed_by`.

## Tests

- `SystemRequirementsTests.test_agreed_needs_the_analysis_the_resolutions_and_every_stakeholder`
- `SystemRequirementsTests.test_a_register_naming_what_is_not_there_is_refused`
- `AssistantTests.test_a_review_alone_keeps_the_saved_requirements`
