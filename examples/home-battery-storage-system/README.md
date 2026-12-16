# Home Battery Storage System (example model)

A 10 kWh wall-mounted home battery for single-family houses with rooftop solar:
it stores surplus PV energy, powers the house at night, backs up critical loads
during grid outages, and takes part in utility demand-response events.

## How it was made

Built on 15 Dec 2026 during a local user test of System Explorer
(origin/main at `cbb70e0`), see
[testing/2026-12-15-local-user-test.md](../../testing/2026-12-15-local-user-test.md).

- Started with `system-explorer models --no-open` on an empty folder, then
  **Projects → New project**.
- Everything was entered through the web UI, driven headless with Playwright
  like a user: the SE Assistant chat went through all eight guided Activities
  plus the optional benchmark. One external entity (Weather forecast service)
  was added by hand with **Add external entity** in the Context view.
- No files were edited by hand. This folder is the app's project folder
  (`models/projects/p20261215211926-63a0/`) copied as written, including `process/` (activity state), `views/`
  (layouts), `baselines/` (one baseline, "Design review 1") and `project.json`.

## Contents

| | Count |
|---|---|
| Stakeholders | 10 (3 categories) |
| External entities in the context | 13 (5 people/roles, 7 external systems, 1 environment) |
| Operational scenarios (use cases with activities) | 3 |
| Stakeholder needs | 13 |
| System requirements (each derived from a need) | 22 |
| Subsystems | 8, with 36 `satisfy` allocations |
| Interfaces | 31 (internal and external) |
| Competing products | 5 |

`system-explorer examples/home-battery-storage-system --check` reports
`OK — 119 elements, no warnings`.

Open it with:

```
system-explorer examples/home-battery-storage-system
```
