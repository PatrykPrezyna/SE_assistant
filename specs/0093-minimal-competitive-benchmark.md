# Spec 0093: A minimal competitive benchmark, without scores

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-ACTV-020, REQ-ACTV-021.

Changes spec 0042 (the ratings, the `each-need-rated` exit rule, the
needs as an input).

## Problem

Benchmark competitive products asked the team to rate every competing
product against every stakeholder need, from 1 to 5. With a dozen needs
and a few products that is dozens of numbers, asked one by one in the
chat, before anything else can be learned from the benchmark. The
scores have no agreed basis yet: the tool has no measures of merit, so
a "3" for one need and a "3" for another are not comparable, and the
numbers cannot yet be used to compare concepts.

## Behavior

The benchmark is kept to a minimum for now: a list of the competing
products, one line on each, and what the team takes from each.

- The register holds, per product, `name`, `description`, and
  `lesson`. There are no ratings.
- A `ratings` key in an older register is ignored. The report says the
  ratings were ignored, and the next apply writes no rating attributes.
- `benchmark.sysml` writes one `part def <Name> :> CompetingProduct`
  per product, with the description and the lesson in its doc, and no
  attributes.
- The activity no longer reads `stakeholder_needs.sysml`: it can be
  done before or without the needs.
- The method is "List of competing products" (`competitor-list`), with
  two steps, list and learn. A state that recorded the old method id
  falls back to it, as for any method the file no longer has.
- Exit rules: `has-product`, `each-product-described`,
  `each-product-has-lesson`. `each-need-rated` is gone.
- A product name the model already uses (the system, a stakeholder,
  `CompetingProduct`) is still refused.
- The assistant asks for the products and the lessons only, and does
  not ask for or invent a score.

## Future work

Measures of merit, and a comparison of concepts against them, are
future work (ROADMAP FEAT-014). A scored benchmark of the competing
products will come back on top of those measures, so a score means the
same thing for each product and each concept.

## Acceptance criteria

- [x] The methodology file declares two steps and three exit rules, and
      no satisfaction scale.
- [x] The worked example has no ratings, and `check` reports it done.
- [x] A register with `ratings` is applied, the ratings are ignored and
      reported, and `benchmark.sysml` has no attribute.
- [x] The benchmark is done in a folder without `stakeholder_needs.sysml`.
- [x] `benchmark_apply` has no ratings in its schema, and the prompt asks
      for no score.
