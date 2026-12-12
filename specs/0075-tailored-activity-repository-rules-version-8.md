# Spec 0075: References to rules version 8 of the Tailored Activity Repository

**Status:** Implemented
**Date:** 2026-12-10

**Superseded:** spec 0095 drops the Tailored Activity Repository. A guided activity names its source activities, tasks and method steps directly, and no `CAxx` id.

Requirements: REQ-ACTV-001, REQ-ACTV-022.

## Summary

Rules version 8 of the Tailored Activity Repository
(`systems-engineering-task-map`, file
`repositories/4_tailored_activity_repository/combined_activity_map.yaml`,
9 December 2026; until 10 December 2026 the combined map was called the
Reference Activity Repository, the name the earlier specs and the rest of
this repository still use) excludes more source activities and single tasks before
the combination (EC1 to EC5), and merges some entries. It has 30
consolidated Activities (`CA01`–`CA30`) and 6 cross-cutting ones
(`X01`–`X06`), numbered densely. `se_assistant_implementation.yaml` next
to it gives each of them a status, and the author's rule of 9 December 2026 is that the guided
activities of this tool and the Tailored Activities match one to one.

The methodology file, the tests and the documents name the new ids. What
the tool does does not change: no task or method step of a guided
activity changes.

## New ids of the guided activities

| Guided activity | Rules version 6 | Rules version 8 |
| --- | --- | --- |
| Identify stakeholders | CA04 | CA03 |
| Define the system context | CA37 | CA28 |
| Define operational scenarios | CA05 | CA04 |
| Define stakeholder needs | CA06 | CA05 |
| Benchmark competitive products | CA03 | CA02 |
| Define system requirements | CA08 | CA06 |
| Decompose the system | CA38 | CA29 |
| Define the interfaces | CA39 | CA30 |

Changes in the repository that touch the guided activities, with no
change to the tool:

- Identify stakeholders: the entry's three planning tasks (INCOSE-020 to
  -022) are excluded by EC2 (planning is project planning, the author's
  definition). INCOSE-019 is now the only task, so the activity carries
  out the whole entry.
- Define system requirements: the entry also holds the analysis and the
  management of the needs and requirements (18 tasks). The tool still
  carries out INCOSE-050 and -054.
- Define the interfaces: INCOSE-103 is part of CA30, so the activity
  names the tasks of one entry only.
- Planning the project (CA02 in rules version 6) is excluded. Adapting the
  development process to the project (CA01) stays future work.
- PDD6-A31, home of the process flow diagram PDD6-M33, is excluded by EC3
  (a service as the product); spec 0043 named EC5, the number of the
  criteria before they were renumbered. Define operational scenarios still
  has no supporting method.

## Check

`python scripts/check_se_assistant_match.py` in `systems-engineering-task-map`
compares `methodology/product-development.yaml` with the status of each
Tailored Activity. After this change it prints no note about differing ids.

## Earlier specs

Spec 0043 names the ids of rules version 6 and stays as written, with a
line at the top that points here.

## Tests

- `SystemArchitectureTests.test_each_activity_names_one_consolidated_activity_of_its_own`
  checks the new ids.
- The other tests that read `reference.activity`, and the assistant prompt
  test, check the new ids.
