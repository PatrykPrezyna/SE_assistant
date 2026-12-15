# Spec 0095: Guided activities name their sources directly

**Number:** This file and `0095-a-repository-per-project.md` both use 0095. They were not renamed, so existing links keep working. This file is how a guided activity names its sources. The other is one GitHub repository per hosted project.

**Status:** Implemented
**Author:** Patryk Prezyna (decision of 2026-12-12), written up by Claude
**Date:** 2026-12-12

Requirements: REQ-ACTV-001 (changed), REQ-ACTV-022 (changed).

Replaces the references of specs 0043 and 0075 (the consolidated
Activities `CAxx` of the combined map). What the tool does does not
change: no method, method step or exit rule of a guided activity changes.

## Problem

Until now each guided activity named exactly one consolidated Activity of
the Tailored Activity Repository (`combined_activity_map.yaml` in
`systems-engineering-task-map`, rules version 8). That repository
combined the two sources first, and the guided activities were matched to
its entries one to one. Three of its entries (CA28, CA29, CA30) existed
only so that this match held.

The author decided on 12 December 2026 that there is no Tailored Activity
Repository any more. A guided activity takes its input directly from the
two extractions of the sources: the author goes through the source
activities that remain after the exclusion and implements one or more of
them as a guided activity, with its methods and their steps. Thesis
Chapter 4 is now "Guided Activities".

## The `reference` of a guided activity

The ids are those of the two extractions in `systems-engineering-task-map`
(`repositories/1_incose_handbook`, `repositories/2_ulrich_eppinger`).

| Key | Content |
| --- | --- |
| `repository` | `systems-engineering-task-map`, or `none` for Describe the project |
| `activities` | the source activities the guided activity draws on: `TPxx-Ayy` (INCOSE handbook) and `PDD6-Ayy` (Ulrich and Eppinger) |
| `tasks` | the handbook tasks it carries out (`INCOSE-nnn`) |
| `methods` | the methods of Ulrich and Eppinger it follows (`PDD6-Mnn`) |
| `steps` | the method steps of these methods it follows (`PDD6-nnn`) |
| `excluded` | Describe the project only: why it names no source activity (EC1) |

The keys `activity` (a `CAxx` id), `supporting_method` and
`supporting_steps` are gone. `tasks` and `steps` keep their meaning.

A guided activity names only source activities that remain after the
exclusion (EC1 to EC5). One guided activity may name several source
activities, and one source activity may be named by several guided
activities (TP02-A02 by the context and by the scenarios, PDD6-A16 by the
decomposition and by the interfaces). The one-to-one rule of spec 0075 is
dropped.

## The nine guided activities

| Guided activity | Source activities | Tasks | Methods and steps |
| --- | --- | --- | --- |
| Describe the project | none (EC1) | | |
| Identify stakeholders | TP02-A01 | INCOSE-019 | |
| Define the system context | TP02-A02, TP04-A01, TP04-A02 | INCOSE-025, -027, -066, -071 | |
| Define operational scenarios | TP02-A02 | INCOSE-023, -024, -026, -028 | |
| Define stakeholder needs | TP02-A03, PDD6-A10 | INCOSE-030 to -032 | PDD6-M09, steps PDD6-035 to -039 |
| Define system requirements | TP03-A02, TP02-A05, TP02-A06, TP03-A03, TP03-A04, PDD6-A11 | 18 tasks, as before | PDD6-M11, steps PDD6-046 and -048 |
| Decompose the system | TP04-A02, TP04-A04, PDD6-A16 | INCOSE-074, -081 | PDD6-M17, steps PDD6-079, -080 |
| Define the interfaces | TP04-A04, TP05-A02, PDD6-A16 | INCOSE-082, -103 | PDD6-M17, step PDD6-082 |
| Benchmark competitive products (optional) | PDD6-A05, PDD6-A11 | | PDD6-M11, step PDD6-047 |

Three things are new against the old references, and follow from naming
the sources directly:

- **Set final specifications (PDD6-A12) is no longer named.** It was part
  of CA06 by the combination. No method of Define system requirements
  uses its method (PDD6-M12).
- **The method steps a method follows are listed.** PDD6-M09 with its five
  steps (method `five-step`) and PDD6-M11 steps 1 and 3 (method
  `specified`) were named only in the `source` text of the method.
- **No guided activity uses an excluded source activity** (the author's
  decision, 12 December 2026). PDD6-M33, the process flow diagram, has its
  home in PDD6-A31, which EC3 excludes (a service as the product). The
  operational scenarios no longer name it: there is no `excluded_source`
  key, and the `source` of the method `process-flow` names the handbook
  only (p. 108, tasks INCOSE-024 and -026) and says that the steps are the
  tool's own. The four steps of the method are unchanged. For the record:
  until this change they were described as following steps PDD6-149, -150
  and -152 of PDD6-M33 (list the steps, arrange them, refine), applied to
  one use of a product (spec 0026).

Counted on 12 December 2026 against the extractions and
`source_exclusions.yaml`: the guided activities draw on 16 of the 42
source activities that remain (12 of 26 of the handbook, 4 of 16 of the
textbook), and name 34 of the 113 remaining handbook tasks and 11 of the
83 remaining method steps.

## Not checked by the tool

The tests check the form of the ids and the list of source activities of
each guided activity. They do not read `systems-engineering-task-map`, so
they do not check that an id exists there or that a named source activity
is not excluded. `scripts/check_se_assistant_match.py` in that repository
compared the methodology file with the status of each consolidated
Activity; it has no object any more.

## Earlier specs

Specs 0025, 0026, 0042, 0043, 0075, 0076, 0077, 0078 and 0083 name `CAxx`
ids and the Reference or Tailored Activity Repository. They stay as
written. Spec 0075 has a line at the top that points here.

## Tests

- `SystemArchitectureTests.test_each_activity_names_its_source_activities_directly`
  (was `test_each_activity_names_one_consolidated_activity_of_its_own`)
- `StakeholderAnalysisTests.test_methodology_file_declares_steps_and_exit_rules`
- `ContextDiagramTests.test_methodology_puts_the_context_after_the_stakeholders`
- `OperationalScenariosTests.test_methodology_places_scenarios_between_context_and_needs`
- `SystemRequirementsTests.test_methodology_declares_the_activity_after_the_needs`
- `SystemArchitectureTests.test_methodology_declares_the_two_activities_last`
- `CompetitiveBenchmarkingTests.test_methodology_declares_the_activity_last_and_optional`
- `AssistantTests.test_tools_and_prompt_follow_the_activity_order`
