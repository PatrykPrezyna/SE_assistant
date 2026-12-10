# Spec 0055: Compact activity layout, arrows that do not cross

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ACT-007.

## Problem

Activity diagrams used a fixed row pitch of 108 pixels for a step about
30 pixels tall, so a short process filled several screens. Steps sat at
the left of their lane, so a diamond (40 pixels wide) and the step below
it were off-centre and every arrow between them had a jog.

When both outcomes of a decision are steps of the same lane, the layout
stacks them. The arrow to the lower one then ran straight down through
the upper one and on top of its arrow (in the CleanClassroom use case,
from `decide1` after CheckDatabase down to PlaceOnUnknownShelf, through
GrabAndPlace). The arrow from the upper step to the merge crossed the
lower step in the same way.

## Behavior

- **Rows.** Each row is as tall as its tallest node, and the gap
  between two rows is 1.5 times the height of a step (the shortest step
  on the diagram, 30 pixels for a one-line step, so 45 pixels). A row
  with no node takes no room. Every node is centred vertically in its
  row, so a horizontal arrow between two nodes of one row is straight.
- **Lanes.** Steps, decisions and merges are centred in their lane, so
  arrows between them in one lane are straight vertical lines. Start
  and end stay centred across all lanes. Fork and join bars span the
  lanes they touch, centred on them.
- **Order.** A node is placed below every node that leads into it,
  including one that was pushed down because its cell was taken. Before,
  the end node could land in the same row as the step before it.
- **Arrows.** No arrow crosses a node other than its own two ends, and
  no two arrows run along the same line. Each arrow takes the first of
  these that is clear:
  1. straight down, when the two nodes are on one axis;
  2. out of a decision's side, across, then down into the target;
  3. down, then across into a merge's side;
  4. across one row, side to side;
  5. down, across, down (the crossing just below the source, halfway,
     or just above the target).
  An arrow none of these fits goes round the side: out of the source's
  side, along a channel 16 pixels clear of the steps it passes, and into
  the target's side. A decision's arrow goes round on the right, an
  arrow into a merge on the left. A second detour that would share a
  channel or a side of a node moves 12 pixels further out, or to the
  other side. The guard of a detour is written beside the channel, just
  below the source.
- Arrows that go back up (a loop) use the same detour.

## Out of scope

- Placing the two outcomes of a decision side by side in one lane. That
  needs wider lanes; the stack and the detours keep the lane width.
- Choosing routes for the fewest crossings between arrows of different
  lanes. Arrows may still cross each other; they never share a line.

## Tests

- `ActivityLayoutTests.test_gap_between_steps_is_one_and_a_half_step_heights`
- `ActivityLayoutTests.test_steps_of_a_lane_line_up_on_one_axis`
- `ActivityLayoutTests.test_arrows_do_not_cross_steps`
- `ActivityLayoutTests.test_arrows_do_not_overlap_each_other`
