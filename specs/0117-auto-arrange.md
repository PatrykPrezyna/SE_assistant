# Spec 0117: Auto-arrange

**Status:** Implemented
**Date:** 2026-12-15

## Problem

New boxes on the stakeholder view, and on the context and benchmark
views, could be given the same position as a box already there. The only
way to separate them was to drag each one.

## Decision

- The Stakeholders, Context and Competitive benchmark views show
  Auto-arrange. It is not on the other views.
- Auto-arrange looks at each column. A column whose boxes overlap is
  stacked downward, using each box's height. A column that does not
  overlap is left as it is, and the button says "Nothing overlaps."
- A position the team saved is kept until that click.
- When an activity places an element that has no saved position, that
  new point is moved down until it is clear of a point already placed.
  The designed row spacing is left alone.
