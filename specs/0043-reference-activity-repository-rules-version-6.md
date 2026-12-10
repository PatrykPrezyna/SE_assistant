# Spec 0043: References to rules version 6 of the Reference Activity Repository

**Status:** Implemented
**Date:** 2026-12-05

**Superseded in part:** spec 0075 moves the references to rules version 8. Its ids win where this spec says otherwise.

Requirements: REQ-ACTV-001, REQ-ACTV-022.

## Summary

Rules version 6 of the Reference Activity Repository
(`systems-engineering-task-map`, file `combined_activity_map.yaml`)
applies the exclusion criteria EC2 to EC5 to the source activities of the
INCOSE handbook and the textbook before they are combined (the author's
decision of 5 December 2026). Until rules version 5 they were applied to
the finished combination. The repository now has 39 consolidated Activities,
numbered densely `CA01`–`CA39`. Each entry carries `previous_id`, its id in
rules version 5.

The methodology file, the tests and the documents name the new ids. What
the tool does does not change.

## New ids of the guided activities

| Guided activity | Rules version 5 | Rules version 6 |
| --- | --- | --- |
| Identify stakeholders | CA10 | CA04 |
| Define the system context | CA65 | CA37 |
| Define operational scenarios | CA11 | CA05 |
| Define stakeholder needs | CA12 | CA06 |
| Benchmark competitive products | CA09 | CA03 |
| Define system requirements | CA14 | CA08 |
| Decompose the system | CA66 | CA38 |
| Define the interfaces | CA67 | CA39 |

The two entries kept for future work: adapting the development process
to the project, CA06 → CA01, and planning the project, CA08 → CA02. The
full table is in the README of `systems-engineering-task-map`, section
"Exclusion before combination".

## The operational scenarios lose their supporting method

Rules version 4 attached PDD6-M33, the process flow diagram of the
textbook (Ulrich and Eppinger, pp. 361-362), to the operational concepts
(now CA05) as a supporting method. Its home, PDD6-A31 "Represent the
system-level design of the service", is excluded by EC5 (a service as the
product). So since rules version 6 the method is not in the repository.

- The `reference` of Define operational scenarios has no
  `supporting_method` and no `supporting_steps`.
- The method `process-flow` is unchanged. Its `source` still names the
  textbook pages, which are outside the repository.
- Benchmark competitive products keeps its supporting method PDD6-M11,
  step PDD6-047, whose home (now CA08) is not excluded.

## Earlier specs

Specs 0025, 0026, 0031 and 0042 name ids of rules versions 3 to 5. They stay
as written, with a line at the top that points here.

## Tests

- `SystemArchitectureTests.test_each_activity_names_one_consolidated_activity_of_its_own`
  checks the new ids, and that the operational scenarios have no
  supporting method.
- The other tests that read `reference.activity` check the new ids.
