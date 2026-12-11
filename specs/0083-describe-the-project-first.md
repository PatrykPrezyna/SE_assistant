# Spec 0083: Describe the project, first

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-ACTV-001 (changed), REQ-ACTV-033.

## Problem

The guided activities started with the stakeholders. Before anyone can
name who has a stake, the team should say what the project is about:
what the product is, who it is for, and what it does for them. The
project already has a place for that text, the description, which is
the doc of the system part def (spec 0063) and is shown on the
Overview. Nothing in the guided flow asked for it.

## Behavior

- A new core activity, **Describe the project**
  (`describe-the-project`), is first in
  `methodology/product-development.yaml` and in
  `assistant/activities.py`. The other activities keep their order and
  move down one (`order` 2 to 9). There are now eight core activities
  and one optional addition.
- Its one method, **Short description**, has three steps (what the
  product is; who it is for and what it does for them; one or two
  sentences, at most 400 characters), three questions, and one exit
  rule, `has-description`.
- **Done** is read from the model each time, not from a state file:
  the activity is done when the project has a description, the same
  text the Overview shows (the doc of the system part def, or the
  `overview.json` description of a project that names no system). A
  description written in the Overview counts as well as one written in
  the chat. With no description and no recorded state, the activity has
  not started.
- The tool is `methodology/project_description.py`. `check` reports the
  description and the exit rule and writes nothing. `apply` writes
  `--description` when given (the system doc when the system part def is
  written by hand, `overview.json` otherwise), then records
  `process/description_state.yaml`.
- The chat tools are `description_check` and `description_apply`
  (`description`, one or two sentences in the team's words). The
  assistant's greeting for a new project asks *What is the product, who
  is it for, and what does it do for them?* The stakeholders follow.
- The worked example (`methodology/example`) has a description, taken
  from the purpose of its context register.

## Reference repository

The activity names no consolidated Activity. The Reference Activity
Repository (rules version 8) excludes Business or Mission Analysis
(TP01) and the mission statement of product planning by EC1: they are
decided before the development project starts. The team brings that
decision in, and this activity records it so that the later activities
have it to refer to. Its `reference` says `repository: none` and gives
the exclusion. It is the one exception to REQ-ACTV-001.

## Tests

- `DescribeProjectTests.test_methodology_puts_the_description_first`
- `DescribeProjectTests.test_done_when_the_overview_shows_a_description`
- `DescribeProjectTests.test_apply_writes_the_system_doc_of_a_new_project`
- `DescribeProjectTests.test_chat_tool_writes_the_description`
- `DescribeProjectTests.test_new_project_greeting_asks_what_it_is_about`
- `SystemArchitectureTests.test_each_activity_names_one_consolidated_activity_of_its_own`
