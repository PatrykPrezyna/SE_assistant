# Spec 0122: The life cycle view, and the review in the model

**Status:** Implemented
**Date:** 2026-12-16

Requirements: REQ-VIEW-067, REQ-VIEW-068, REQ-ACTV-044, REQ-SSOT-009.
Changes REQ-ACTV-032, REQ-SSOT-001 and REQ-VAL-006.

## Problem

The output of a guided method must be in the SysML v2 model and on a view
that comes with the tool. Two methods did one of the two:

- `life-cycle-concepts` (spec 0076) writes everything to `life_cycle.sysml`,
  and no view shows it.
- `agreed` (spec 0078) writes the resolved issues to the model, and no view
  shows them. The analysis and the stakeholders' reviews were only in
  `process/system_requirements_review.yaml`.

## Decision

**This reverses choice 1 of spec 0113** ("The stakeholders' agreement to the
requirements stays out of the model") and the part of REQ-ACTV-032 that kept
the analysis and the reviews out of the model. Who agreed to which
requirements, and what the analysis found, is a result of the method. It has
to survive without the `process/` folder, like the rest.

Only the open issues stay in `process/system_requirements_review.yaml`. They
are work in progress, and the method is not done while one is open. The file
goes when there is none.

Where specs 0076 and 0078 speak of a register, spec 0113 is right, and this
spec after it.

## Part 1: the Life cycle view

`apply` of Define operational scenarios writes `views/life-cycle.json` when
`life_cycle.sysml` exists and no view shows it yet. A project that uses only
the default method has no such file, so it gets no new view.

```json
{"version": 1, "name": "Life cycle", "kind": "life-cycle",
 "description": "...", "elements": [], "nodes": {}, ...}
```

The view is known by its `kind`, not by its name: a diagram the team calls
"Life cycle" stays a diagram. When the team already has a file of that name,
the new one is `life-cycle-2.json`. A renamed view stays as it is.

It opens as a read-only page, like the requirements table (spec 0087), with
the label **Table** in the views panel:

| Section | Shows | When it is missing |
|---|---|---|
| Operational concept | the paragraph | Not written yet. |
| Life cycle stages | each of the four stages with its scenarios, or "Not relevant" and the reason. A stage the list does not know comes after them | Not considered yet. |
| People | for each person: what they must know or be able to do, and what is easy to get wrong | No note yet. |
| Constraints on the solution | each constraint and its source, or "There are none" and the reason | Not listed yet. |

`life_cycle.sysml` is written as before. When an apply changes it, the report
names the Life cycle view first, so the chat opens it.

## Part 2: the review in the model

In the package `SystemRequirements`:

```sysml
doc RequirementsAnalysis /* Both sets are complete. */

metadata def StakeholderReview {
    doc /* A stakeholder's review of the requirements, and whether they agree to them. */
    attribute agreed : Boolean;
    attribute date : String;
    attribute notes : String;
}

@StakeholderReview about Nurse {
    agreed = true;
    date = "2026-12-10";
    notes = "Agreed at the review.";
}
```

- `agreed` is always written. `date` and `notes` are written when there are any.
- A review is known by its stakeholder. When the stakeholder agrees later,
  the value changes in place, and a comment or an attribute added by hand
  stays.
- The resolved issues are written as before (`@ResolvedIssue`).
- Nothing is written before there is something to say: a project on the
  default method has the same file as before.
- The text of the analysis cannot contain `/*` or `*/`.

**The view.** Below the table of the System requirements view, the section
**Review** has the analysis, each resolved issue with its resolution and the
requirements it is about, and each stakeholder with whether they agreed, when,
and their notes. Without any of the three there is no section. Another
requirements view the team made does not have it: the review is about the
whole set.

### An older project

The first `apply` moves the analysis and the reviews from the YAML file into
the model and rewrites the file with the open issues only, or deletes it.

- What the model does not say yet is moved without a question. This is also
  true for a register from before spec 0113.
- When the model has an analysis, or reviews, and the file says something
  else, nothing is written and the report lists each difference. The team
  picks with `keep`, as in spec 0113; `register` means the file.
- An entry of the file that no activity reads is named in the report, because
  it does not go to the model.

A rename of a stakeholder changes the review in the model like any other
statement. In a project that is not converted yet it still changes the YAML
file.

## How the page gets the data

The parser reads these statements into the model JSON:

- `lifeCycle`: `concept`, `stages`, `usability`, `constraints`,
  `noConstraints`
- `requirementsReview`: `analysis`, `issues`, `reviews`

Each is `null` when the model says nothing about it. Nothing is read from
`process/` or from a state file.

**Not shown (spec 0119).** These statements are now on a view, so the reason
they are not in the "not shown" list is that they are shown. One the page
cannot show does count: the metadata inside an element instead of in a
package, or an attribute in it that the page does not know.
`@DeferredStep` and `@DeferredConstraint` are still on no view; the assistant
reports them.

## Not in scope

- The kind, metric or verification method in the requirements table.
- The steps and the exit rules of the methods.
- The open issues on the page: the page shows the model.

## Tests

- `MethodOutputTests`: both methods from a copy of the example to `done`,
  everything read back without `process/`, the migration, `keep`, the rename,
  a second apply, edits by hand, the default methods.
- `TeamRecordTests`: what the parser reads and what it reports as not shown.
- `LifeCycleViewTests`, `RequirementsReviewTests`: the pages.
- The official parser on a project in which both methods are done
  (`MethodOutputTests.test_the_official_parser_accepts_both_outputs`). Like
  the other tests of that parser it is opt-in, with
  `SYSML_OFFICIAL_CHECK_TEST=1`, and is skipped without it.
