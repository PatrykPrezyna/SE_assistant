# Spec 0115: A need is shown once

**Status:** Implemented
**Date:** 2026-12-15

## Problem

A newer need was written with the sentence both as its doc and as
`attribute statement`. The stakeholders view drew the text twice.

## Decision

- The doc is the need. `statement` is written only when the stakeholder's
  own words differ from that text.
- Reading a need drops a statement that is the same sentence as the doc,
  so the next apply does not write it back.
- The parser hides an attribute whose quoted value repeats the element's
  doc. An existing model is shown once without rewriting its files.
- A statement that differs, such as the five-step method's own words,
  stays.
