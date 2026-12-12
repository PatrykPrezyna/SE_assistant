# Spec 0098: Requirement fields and deferred reasons live in the model

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-SYSREQ-006, REQ-SYSREQ-007, REQ-PARSE-021, REQ-VIEW-056.

REQ-PARSE-020 is the nested-connection requirement (spec 0096). This
parser requirement is REQ-PARSE-021, the next free number after that.
REQ-SYSREQ-006, REQ-SYSREQ-007, REQ-VIEW-056, and REQ-VIEW-057 (spec
0099) were still free after spec 0096 and spec 0097 landed. Specs 0098
and 0099, and BUG-055 and BUG-056, did not collide with 0096, 0097,
BUG-053, or BUG-054.

## Problem

Define system requirements keeps two things that the team agreed only in
`process/system_requirements.yaml`:

- A need with no requirement of its own is listed under `deferred` with
  a reason. The requirements table then says "No requirement is derived
  from this need yet" and does not say why.
- The verification method, success criterion, rationale, and the other
  fields of the specified method (kind, metric, unit, marginal, ideal,
  criticality, constraint, scenario steps) are in the register and the
  state. The SysML written for every method was the same: name, subject,
  `doc`, and one derivation. A diff of the model cannot see that a test
  method was dropped.

A requirement traces to one need. That stays. Several needs per
requirement was considered and is not the rule.

## Behavior

- **One need.** The register still has `need:`. Apply still writes one
  `#derivation connection` per requirement. The assistant is told to
  keep the same requirement id when the text or the name changes.
- **Deferred reason.** Apply writes, inside `system_requirements.sysml`,

  `comment DeferredNeed5 about <NeedName> /* Deferred: <reason> */`

  for each deferred need (the comment name is `Deferred` plus the need
  id, so `NEED-5` becomes `DeferredNeed5`). The parser records a comment
  of that form on the element it is about, as `deferred`. A comment
  whose body does not start with `Deferred:` is not a deferral. A
  target that does not resolve warns. The requirements table shows
  `Deferred: <reason>` where it used to say that nothing is derived yet.
- **Fields.** Apply writes each present specification field as an
  attribute on the requirement: `kind`, `metric`, `unit`, `marginal`,
  `ideal`, `criticality`, `verificationMethod`, `successCriterion`,
  `rationale`, `constraint`, `scenarioSteps`. A register that has none
  of them still applies and writes no attribute. A `;`, `{`, or `}`
  inside a double-quoted attribute value stays part of the value.
- The analysis, the issues and the reviews of the agreed method stay in
  the register, the state and the report.

An existing model with no such comment and no such attributes still
parses. An existing register that uses `need:` still loads.

## Tests

- `ParserTests.test_deferred_comment_about_a_need_is_kept`
- `ParserTests.test_quoted_attribute_on_a_requirement_keeps_punctuation`
- `SystemRequirementsTests.test_deferred_need_is_done`
- `SystemRequirementsTests.test_example_parses_and_derives`
- `SystemRequirementsTests.test_specification_fields_are_written_into_the_requirement`
- `SystemRequirementsTests.test_prompt_keeps_one_need_and_names_the_model_fields`
- `SystemRequirementsTests.test_apply_reproduces_the_example`
- `RequirementsTableTests.test_a_deferred_need_shows_its_reason`
