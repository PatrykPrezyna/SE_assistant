# Spec 0086: The detail card opens on every selection, in the lower right

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-VIEW-052.

## Problem

The detail sheet (spec 0044) opened only on a clean tap on an element in
a structure view. A press that moved the pointer 4 px or more counted as
a drag; selecting from the element tree, a search, or a new element
only highlighted it; the traceability view never showed it. After a
rename it did open, so the owner saw it sometimes and not other times.
In a window narrower than 900 px it was a full-width bottom sheet.

## Behavior

- Every selection of an element opens its detail card: a click or a
  press on the element (the card stays up while the element is dragged),
  the element tree, a search hit, a deep link, a newly added element,
  and a rename. `selectNode` opens it, so no path is left out.
- The traceability view shows the card too. Its thread highlight is
  unchanged.
- An id the model does not define (an activity step) has no card; it
  closes an open one. Selecting a connection opens no card.
- A click on the empty canvas, Escape, or the card's close button
  closes it, as before.
- The card sits in the lower right corner at every window width: 16 px
  from the bottom, 72 px from the right (clear of the zoom bar), at most
  420 px wide and half the window high. In a window 900 px or wider it
  moves left of the open chat panel. In a narrower window it covers the
  legend, not the whole bottom edge, and has no drag handle.

## Tests

- `InterfacePolishTests.test_every_selection_opens_the_detail_card`
- `InterfacePolishTests.test_page_ships_the_polish_chrome`
- `TraceAndInterviewDomTests.test_click_on_a_trace_view_opens_the_sheet_too`
