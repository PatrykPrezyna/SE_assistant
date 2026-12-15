# Spec 0042: Benchmark competitive products, the eighth guided activity

**Status:** Implemented
**Date:** 2026-12-05

**Superseded in part:** spec 0093 removes the ratings, the `each-need-rated` exit rule, and the needs as an input: the benchmark is a list of products with a description and a lesson each, and scores wait for measures of merit. Spec 0043 moves the repository references to rules version 6 of the Reference Activity Repository (CA09 is now CA03, CA14 CA08). Its ids win where this spec says otherwise. Spec 0059 moved this activity to last and made it optional. Spec 0083 added Describe the project, so the benchmark is the ninth activity. The checklist line that says it is fifth records this spec as it was accepted, not the current order.

Requirements: REQ-ACTV-020, REQ-ACTV-021.

## Summary

A new guided activity, **Benchmark competitive products**, carries out
CA09 of the Reference Activity Repository (`systems-engineering-task-map`,
rules version 5). The team lists the products it competes with, rates
how well each one satisfies each stakeholder need, and notes what it
takes from each. The result shows where the product can stand out and
which ideas are worth reusing.

It comes fifth, after Define stakeholder needs and before Define system
requirements. The ratings need the stakeholder needs, and the textbook
uses the benchmark to set the target specifications (Ulrich and
Eppinger, p. 99), which is the work of the system requirements here.
The activities after it move down one place: system requirements 6,
decomposition 7, interfaces 8.

## Where the activity comes from

| | |
|---|---|
| Consolidated Activity | CA09 Benchmark competitive products. Source activity PDD6-A05 "Benchmarking of competitive products" (Ulrich and Eppinger, pp. 16-18). No INCOSE task. |
| Method in the repository | None of its own. A high-confidence group of the combination ("Benchmarking of competitive products realised inside later methods") names step PDD6-047 as its main method. Rules version 5 attaches PDD6-M11, step 2 (PDD6-047, p. 99), to CA09 as a supporting method. Its home stays CA14. |
| Method of the tool | The chart of perceived satisfaction of the needs from PDD6-047, with one line per product and a note on what the team takes from it. The metric chart of the same step is not used: the tool has no metrics. The steps are the tool's own. |

## The activity

```yaml
- id: benchmark-competitive-products
  order: 5
  reference: {activity: CA09, supporting_method: PDD6-M11, supporting_steps: [PDD6-047]}
  inputs: {needs: stakeholder_needs.sysml}
  methods:
    - id: perceived-satisfaction
      steps: list, rate, learn
      exit: has-product, each-product-described, each-need-rated, each-product-has-lesson
  tool: methodology/competitive_benchmarking.py
  register: process/benchmark.yaml
  outputs: {benchmark: benchmark.sysml, view: views/benchmark.json, state: process/benchmark_state.yaml}
```

**Register.**

```yaml
system: GreenhouseBox
products:
  - name: GardenFrame
    description: An unheated cold frame for seedlings.
    lesson: Cheap and simple; the box must beat it on cold nights.
    ratings:
      NEED-1: 2
      NEED-2: 3
```

A rating is an integer from 1 (the need is not satisfied at all) to 5
(fully satisfied), as the customers perceive it. A need id is one of
`stakeholder_needs.sysml`.

**Model.** `benchmark.sysml`, package `CompetitiveBenchmarking`:

```
abstract part def CompetingProduct { doc /* ...the scale... */ }
part def GardenFrame :> CompetingProduct {
    doc /* An unheated cold frame for seedlings. What we take from it: ... */
    attribute satisfiesWarmSeedlings : Integer = 2;
}
```

One attribute per rating, named `satisfies` and the need's name. A need
that is not rated has no attribute.

**View.** `views/benchmark.json`, "Competitive benchmark": the abstract
`CompetingProduct` above, the products in a row below it. Positions the
team has set are kept.

**Exit rules.**

| Id | Met when |
|---|---|
| `has-product` | the register lists at least one product |
| `each-product-described` | every product has a description |
| `each-need-rated` | every product has a rating for every stakeholder need |
| `each-product-has-lesson` | every product has a note on what the team takes from it |

A product with a name the model already uses (the system, a stakeholder,
a need) is refused, as are a rating outside 1 to 5 and a need id that is
not in `stakeholder_needs.sysml`. Nothing is written then.

## The assistant

Tools `benchmark_check` and `benchmark_apply`. `benchmark_apply` takes the
whole list of products. The rules in the prompt: do not invent a
product, a rating, or a lesson; ask for the ratings need by need; the
ratings are what the customers perceive, not a datasheet.

## Acceptance criteria

- [x] The methodology file lists eight activities; the benchmark is fifth
      and names CA09.
- [x] `check` on a folder without a register reports the activity open
      and writes nothing; `apply` writes a register template.
- [x] `apply` on a complete register writes `benchmark.sysml`, the view,
      and a state with `status: done`; the explorer reads the file
      without a warning.
- [x] A rating of 6, an unknown need id, and a product named like a
      stakeholder are refused, and nothing is written.
- [x] The worked example has a benchmark, and `check` reports it done.
- [x] The assistant offers the benchmark after the needs and the system
      requirements after the benchmark. The end-to-end test walks eight
      activities.

## Out of scope

- The metric benchmarking chart of PDD6-047 (values per metric). It needs
  metrics, which no activity of the tool has.
- Competitive maps for the final specifications (PDD6-052) and related
  products as a source of concepts (PDD6-056).
