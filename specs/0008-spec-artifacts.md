# Spec 0008: Requirements catalog, known bugs, and roadmap

**Status:** Implemented (documentation only)
**Date:** 2026-11-30

Depends on specs 0001–0007 and on `FEATURES.md`. This change does not
alter application code. It records the behavior those specs and the
feature reference already describe, including project naming (0005),
activity direct editing (0006), and the Masterclass infusion pump plus
the Cool Spine lock (0007).

## Summary

The repo had feature specs and `FEATURES.md`, and an informal
`TODO.md`. It did not have a requirements catalog, a bug list, or a
backlog with ids. Later pull requests need one place to update.

## Acceptance

- [x] `REQUIREMENTS.md` groups EARS requirements by area, each with a
      stable id, status (implemented, partial, or planned), a source,
      and the test method that verifies it, or `none`.
- [x] `KNOWN_BUGS.md` lists the parser gaps that are still true,
      including constraint and objective bodies, `ScalarValues` / `SI`
      imports, the `DS_Views` view declaration, the start transition,
      the book trace forms, and part-based perform.
- [x] `ROADMAP.md` carries every `TODO.md` item. Shipped items are
      marked shipped. `TODO.md` points at the roadmap.
- [x] `FEATURES.md` matches specs 0005–0007 where a sentence had gone
      stale, without a rewrite.
- [x] `CLAUDE.md` states the spec-driven workflow, and `AGENTS.md`
      points at it. Spec 0009 moves those rules into `AGENTS.md`;
      `CLAUDE.md` is only a pointer.
- [x] No password value is written down.
- [x] `VISION.md` states the product intent from the thesis, and
      `REQUIREMENTS.md` opens with stakeholder needs REQ-STK-001–015.
      System requirements name the stakeholder need they satisfy when
      the link is clear.
- [x] `ROADMAP.md` keeps the author's three examples first (what changed,
      email or wiki notes, CAD via MCP) and still carries the earlier
      backlog.
- [x] `ARCHITECTURE.md` no longer says the explorer never edits the
      model, or that the assistant is a separate application.

## Non-goals

- No parser, viewer, or server change.
- No new product behavior beyond the catalog.
