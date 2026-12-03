# Spec 0030: Views are listed in the order the activities make them

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-VIEW-015.

## Problem

The view dropdown, the server's view listing, and the published viewer
listed views alphabetically. In a project built with the guided activities
that put Context before Stakeholders and Decomposition before System
requirements, which is not the order the team made them in or reads them
in.

## Behavior

- `GET /api/views` lists the views in the order of the guided activities
  (`ACTIVITIES` in `src/assistant/activities.py`): Stakeholders, Context,
  the use-case activity views, System requirements, Decomposition,
  Interconnections.
- A view owned by more than one activity (Stakeholders, written by both
  stakeholder activities) takes the first activity's place.
- An activity view (`"kind": "activity"`) takes the place of the activity
  that writes one per use case (Define operational scenarios).
- Every other view (the team's own, the auto-created Default) comes after
  all of them.
- Within one place, views are listed in the order they were made. A view
  created with `POST /api/views` carries a `created` timestamp (UTC,
  ISO 8601 with microseconds). A view without `created` was made before
  the stamp existed and comes first. Ties fall back to the name.
- Each listing entry and the `POST /api/views` response carry `order`, the
  view's place. The viewer sorts by `order` only, with a stable sort, so
  a view made in the session lands after the views already in its place
  and the list does not jump when the page reloads.
- `--publish` writes `views.json` in the same order.
- When the assistant package is not importable, every view has order 0
  and the list falls back to creation order, then name.

## Tests

- `ViewApiTests.test_listing_follows_the_activity_order_not_the_alphabet`
- `ViewApiTests.test_views_made_in_the_explorer_list_in_creation_order`
- `ViewApiTests.test_viewer_keeps_the_server_order_of_views`
- `ViewApiTests.test_created_view_is_seeded_empty`
- `PublishTests.test_publish_writes_views_docs_and_skips_activity`
