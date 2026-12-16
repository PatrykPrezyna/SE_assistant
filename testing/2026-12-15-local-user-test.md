# Local user test — 15 Dec 2026

**Tester:** Grok Bot, acting as a user (web UI only, no code changes).
**Build:** origin/main `cbb70e0` ("option c implemente"), System Explorer 0.2.0.
**Where:** a Linux box, Python 3.13 venv, `pip install -e .`, headless Chromium
via Playwright. The SE Assistant used Parley (`claude-haiku-4-5`) through
environment variables. No GitHub push config, so no `se-project-*` repositories
were created.
**Model built:** Home Battery Storage System, now in
[examples/home-battery-storage-system/](../examples/home-battery-storage-system/).

Bug numbers are provisional (BUG-064 upward), because KNOWN_BUGS.md is being
edited in open PR #30. Screenshots referenced as `evidence/…` are kept on the
test box at `/workspace/se-local-test-20261215/evidence/`. The most important
ones are copied to [`testing/2026-12-15-local-user-test/`](2026-12-15-local-user-test/).

## Summary

- All eight guided Activities plus the optional benchmark were completed
  through the chat: 10 stakeholders, 13 context entities, 3 scenarios,
  13 needs, 22 requirements, 8 subsystems, 31 interfaces, 5 competitors.
  `--check` says `OK — 119 elements, no warnings`.
- The guided flow works end to end and is fast. The main problems are
  in the **assistant's honesty about what it wrote** (BUG-065, BUG-066),
  **deep links to a view** (BUG-064), and **diagram labels and layout**
  (BUG-067 to BUG-072).
- Test suite: 851 tests, 3 failures, 7 errors. 7 are the known ones; 2 are
  a missing PyYAML in a clean install; 1 is new (see *Test suite*).
- The three known issues were **not reproduced** locally (see *Known issues*).

## Bugs

| ID | Severity | Title |
|---|---|---|
| BUG-064 | Medium | A link with `&view=<view>` opens the Overview, not the view |
| BUG-065 | High | The assistant says it wrote a change that is not in the model |
| BUG-066 | Medium | The assistant says all Activities are done while the Overview says one is open |
| BUG-067 | Low | Activity step labels split acronyms ("SoC" becomes "so c") |
| BUG-068 | Medium | Competitive benchmark: boxes overlap, names cut off, text overflows |
| BUG-069 | Low | Context diagram: first layout overlaps boxes |
| BUG-070 | Low | Interconnections: edge labels overlap and are clipped by boxes |
| BUG-071 | Low | Expert mode: view names in the nav become raw names broken mid-word |
| BUG-072 | Low | Activity diagram: start node sits in another lane than the first step |
| BUG-073 | Low | A view the assistant creates is missing from the nav until reload |
| BUG-074 | Low | Two tests need PyYAML, which a clean install does not have |
| BUG-075 | Low | New test failure: ActivityLayoutTests lane alignment off by 0.5 px |
| BUG-076 | Low | Console 404s on every load: `/auth/me` (local), `/api/session` (hosted) |
| BUG-077 | Low | The SysML-check notice is hidden behind the edit bar |

### BUG-064 — A link with `&view=<view>` opens the Overview, not the view (Medium)

- **Steps:** Open a project, open the Context view, copy the address
  (`?project=<id>&view=context`). Open it in a new tab (enter the name when
  asked), or reload the same tab.
- **Expected:** The Context view opens. Help says: "Share a view — Open the
  view, then copy the address from the browser. The link opens the same
  project and view." README says the same.
- **Actual:** The Overview opens. The address keeps `&view=context` on reload,
  and loses it after the name screen. Happened on both paths.
- **Screenshot:** `testing/2026-12-15-local-user-test/35b-link-after-name-gate.png`, `evidence/44-help.png`

### BUG-065 — The assistant says it wrote a change that is not in the model (High)

- **Steps:** During *Define stakeholder needs*, ask: "Yes, add NEED-14 for
  SolarDistributorAndReseller…".
- **Expected:** NEED-14 is written, or the assistant says why not.
- **Actual:** It answered "NEED-14 is now in the model … The stakeholder needs
  activity is now complete", and listed 13 needs. `stakeholder_needs.sysml`
  had no NEED-14, and the Overview still said "1 of 8 stakeholders has no need
  yet". Only after I pointed it out did a second request write it.
  The same pattern appeared at the start: the quick reply "Yes, that works"
  for the description wrote nothing (status "Need a detail before changing
  the diagram."). The assistant proposed the text again, and it was written
  only on "please write it into the model".
- **Why it matters:** a user trusts the chat summary and moves on with a
  model that lacks what the chat says it has.
- **Screenshot:** `testing/2026-12-15-local-user-test/28-needs-fix2-00.png`, `evidence/11-describe-confirm-00.png`

### BUG-066 — The assistant says all Activities are done while the Overview says one is open (Medium)

- **Steps:** Identify stakeholders with internal roles (Product development
  team, Contract manufacturer), add needs for the external ones, and finish
  the remaining Activities.
- **Expected:** The chat and the Overview agree. Either the needs Activity
  is done, or the chat says why it is not.
- **Actual:** The chat said "All eight core activities are now done" (twice).
  The Overview said "7 of 8 activities done — Define stakeholder needs: In
  progress · 0 of 1 exit rules met". **Cause:** *Identify stakeholders*
  creates the abstract categories (Customer, InternalStakeholder,
  RegulatoryStakeholder) but specializes every stakeholder from
  `Stakeholder` directly (`category: unset` in `process/needs_state.yaml`).
  So the internal team counts as a stakeholder that needs a need. It
  became consistent only after I asked the assistant to classify the
  stakeholders.
- **Screenshot:** `testing/2026-12-15-local-user-test/30-overview.png`, `evidence/26-interfaces2-00.png`

### BUG-067 — Activity step labels split acronyms ("SoC" becomes "so c") (Low)

- **Steps:** Write a scenario step named `BatteryReachesReserveSoC` or
  `SystemChecksSoCAboveBackupReserve`. Open the activity view.
- **Expected:** "Battery reaches reserve SoC".
- **Actual:** "Battery reaches reserve so c", "System checks so c above
  backup reserve". Similar: "LGRESU prime 10" for `LGRESUPrime10H` on the
  benchmark diagram.
- **Screenshot:** `testing/2026-12-15-local-user-test/31-view-03-daily_solar_self_consumption.png`, `evidence/18-scenario3-00.png`

### BUG-068 — Competitive benchmark: boxes overlap, names cut off, text overflows (Medium)

- **Steps:** Finish *Benchmark competitive products* with 5 products, each
  with a lesson. Open *Competitive benchmark*, click Fit.
- **Expected:** Five readable boxes under *Competing product*.
- **Actual:** The boxes overlap. The names are cut off ("Tesla powe",
  "Sonnen batterie 1"). The `lesson = "…"` line runs past the box into
  the next one.
- **Screenshot:** `testing/2026-12-15-local-user-test/31-view-09-competitive_benchmark.png`

### BUG-069 — Context diagram: first layout overlaps boxes (Low)

- **Steps:** Finish *Define the system context* with 12 entities and open
  the Context view.
- **Actual:** Homeowner lies on top of *Installation environment* and
  *Installer*. The name "Installation environment" is cut off.
- **Screenshot:** `testing/2026-12-15-local-user-test/31-view-01-context.png`

### BUG-070 — Interconnections: edge labels overlap and are clipped by boxes (Low)

- **Steps:** Finish *Define the interfaces* (8 subsystems, 18 internal
  interfaces). Open *Interconnections*.
- **Actual:** Labels sit under boxes ("…l voltages and temperatures (signal)",
  "g (mechanical)") and on top of each other. External interfaces are not
  shown in this view, which may be intended.
- **Screenshot:** `testing/2026-12-15-local-user-test/31-view-08-interconnections.png`

### BUG-071 — Expert mode: view names in the nav become raw names broken mid-word (Low)

- **Steps:** Press **Expert**.
- **Actual:** The nav shows "DailySolarSelfCons umption", "DemandResponseE
  vent" and "GridOutageBackup" instead of the readable names that Standard
  mode shows.
- **Screenshot:** `testing/2026-12-15-local-user-test/42-expert-mode.png`

### BUG-072 — Activity diagram: start node sits in another lane than the first step (Low)

- **Actual:** In *Grid outage backup*, the start node is in the UtilityGrid
  lane, but the first step is in the system lane. In *Demand response event*,
  the start node is in the system lane, but the first step is in the DR
  server lane.
- **Screenshot:** `testing/2026-12-15-local-user-test/17-scenarios2-00.png`, `evidence/18-scenario3-00.png`

### BUG-073 — A view the assistant creates is missing from the nav until reload (Low)

- **Steps:** In *Define operational scenarios*, ask for a second scenario
  (Daily solar self-consumption) in the same chat turn as another change.
- **Expected:** "Daily solar self consumption" appears in Views.
- **Actual:** `views/activity-dailysolarselfconsumption.json` existed, but the
  nav listed only *Grid outage backup*. It appeared after a reload.
  Seen once.
- **Screenshot:** `testing/2026-12-15-local-user-test/17-scenarios2-00.png`

### BUG-074 — Two tests need PyYAML, which a clean install does not have (Low)

- **Steps:** `python -m venv v && v/bin/pip install -e . && v/bin/python tests/test_system_explorer.py`.
- **Actual:** `SystemArchitectureTests.test_each_activity_names_its_source_activities_directly`
  and `DescribeProjectTests.test_methodology_puts_the_description_first` error
  with `ModuleNotFoundError: No module named 'yaml'`. README says the tool
  has no dependencies. Either skip these tests without yaml, or list a
  test extra.

### BUG-075 — New test failure: ActivityLayoutTests lane alignment off by 0.5 px (Low)

- `ActivityLayoutTests.test_steps_of_a_lane_line_up_on_one_axis`:
  `AssertionError: 2 != 1 : {346.0, 346.5}`. This is not in the list of
  known failures.

### BUG-076 — Console 404s on every load (Low)

- Local mode: `GET /auth/me` gives 404 on every project open (the name screen's
  fallback). Hosted mode with a guest: `GET /api/session` gives 404. This is
  harmless but noisy in the console.

### BUG-077 — The SysML-check notice is hidden behind the edit bar (Low)

- **Steps:** Expert → click **SysML: not checked** (the parser is not installed).
- **Actual:** The notice "The official SysML v2 parser is not installed…"
  appears behind the floating edit bar and is cut off on both sides.
- **Screenshot:** `testing/2026-12-15-local-user-test/43-sysml-check.png`

## UX problems and confusing wording (not bugs)

1. **Quick replies disappear after a reload.** The chips ("Yes, that works")
   are gone when the page is opened again. Typing the same words did not
   act like the chip (BUG-065).
2. **The chat repeats status lines.** One scenario turn printed "Updated the
   activity in the SysML model." ten times in a row (`evidence/17-scenarios2-00.png`).
3. **The status lines contradict each other.** "Need a detail before changing
   the diagram." came right before "Updated the model: Benchmark competitive
   products." (`testing/2026-12-15-local-user-test/22-benchmark2-00.png`).
4. **The assistant moves on alone.** After the scenarios it started the needs
   ("Let me start with the Homeowner…") without being asked.
5. **The assistant ignores some requests.** It kept UtilityGrid as an actor of
   *Demand response event* after I asked to remove it. It typed
   GridOperator as both a stakeholder and `ExternalSystem` in the context,
   and added a second, duplicate DR interaction for it. It also wrote
   typos into names (`UtilityDRServerSendsDischargDispatch`,
   `ContinuousDischargepower`). From the five uses I listed, it created
   only the three I described in detail.
6. **"This is the first visit from this browser"** shows on every reload
   within 30 minutes (VISIT_GAP_MS), even after many visits. A returning
   user reads this as "my visits are not remembered".
7. **The baseline comparison says the same thing twice:** "Nothing has
   changed since the baseline Design review 1 on 15 Dec." and "Nothing
   changed in the model since Design review 1".
   After an edit the sentence, "Since the baseline Design review 1 on 15 Dec,
   a part was added.", works well, but it does not mention the 1 changed
   element. (`testing/2026-12-15-local-user-test/41-what-changed-baseline.png`)
8. **Stakeholders and Traceability are unreadable at Fit** (28–29 %) with 10
   stakeholders, 13 needs and 22 requirements.
9. **Lane headers show raw names** (`RooftopPVArray`), while the steps are
   readable ("Produce surplus solar power").
10. **The edit-bar hint shows a raw name:** "Add external entity
    WeatherForecastService".
11. **`ProjectContext.sysml`** stays empty, and its comment says "Add each one
    as a part def in this file", but the context goes into `context.sysml`.
12. **Connection names are whole sentences** made into identifiers
    (`receivesTelemetryDataSendsUserSettingsAndFirmwareUpdatesOverWiFi`).
13. **There is no export in the UI.** No PNG/SVG of a diagram. The PowerPoint
    report is hidden (spec 0103). Only "Open in VS Code" leads out.
14. **The chat panel reopens** on every page load after it was closed.
15. **The name screen** ("Who is working on this project?") appears on every
    new tab, by design (spec 0080). The name is prefilled, but it is one more
    click each time.
16. **Hosted mode without assistant settings** shows "The assistant could not
    start (404)". "The assistant is not set up on this server" would be clearer.
17. **View-only mode** still shows active "Start in Chat" buttons on the
    Overview. The chat then says it is view only.
18. **The right-click menu** that the README mentions did not appear when
    right-clicking an entity's label in the Context view (headless). This is
    not confirmed as a bug.

## Setup findings

- **Setup was quick.** `pip install -e .` → `system-explorer <folder>` → New
  project works as the README says. The assistant was enabled from
  environment variables.
- **The README "Optional extras" table is broken:** the hosted-mode paragraph
  sits inside it. So the rows "Check the model with the official SysML v2
  parser", "Follow the guided systems-engineering activities" and "Fix a
  problem" render as stray text after the paragraph.
- **Startup messages are lost in a redirected log.** With stdout redirected
  to a file, the startup lines ("SE assistant enabled …") did not appear
  until exit (no flush). `PYTHONUNBUFFERED=1` fixes it.
- **The edit lock cannot be tested in local mode.** By design (spec 0101),
  local mode has no lease. To test it, I ran `system-explorer-cloud` on the
  box with `PROJECTS_STORAGE=legacy`, `GIT_REMOTE` set to a **local bare
  repository**, dummy OAuth values, a dummy token and guest sign-in. It
  worked without touching GitHub. This recipe is not documented. A
  "local multi-user test" section in docs/hosting.md would help.
- **Hosted mode defaults Review to a real address.** Without `REVIEW_EMAIL`,
  the Review form e-mails `patryk78@mit.edu`. This is risky for local tests.
  I set `REVIEW_EMAIL=off`.

## Known issues (confirm or deny)

| Known issue | Result |
|---|---|
| Lock release takes about 150 s after a tab closes | **Not reproduced locally.** With two guests on `system-explorer-cloud`, closing the editor's tab let the other user see "No one is editing this project." after **10 s** (two runs). The sendBeacon release works, and the 12 s heartbeat picks it up. The 150 s on Render may come from the proxy or the beacon. |
| A take-over toast stays on screen after Start editing | **Not reproduced.** No visible `#toast` right after Start editing, nor 10 s later. Take over also worked: the other page went view only within one heartbeat. |
| "8of 8" is missing a space | **Not seen.** The Overview showed "7 of 8 activities done" and "All 8 activities are done". The places in the code that build "N of M" all have spaces. |

Screenshots: `testing/2026-12-15-local-user-test/51-lock-bob-view-only.png`, `evidence/52-lock-after-alice-closed.png`,
`evidence/53-lock-bob-editing.png`, `evidence/55-bob-taken-over.png`.

## Test suite

`python tests/test_system_explorer.py` in a clean venv: **851 tests, 279 s,
3 failures, 7 errors, 1 skipped.**

- Known (7): 5 × `ExploratoryFixesTests` camera tests (errors),
  `EndToEndFlowTests.test_empty_project_walks_the_eight_activities`,
  `ViewRenderingTests.test_bootstrap_creates_traceability_view`.
- Missing PyYAML (2): see BUG-074.
- New (1): `ActivityLayoutTests.test_steps_of_a_lane_line_up_on_one_axis`, see BUG-075.

## What worked well

- All nine Activities ran in about 20 chat turns. The assistant writes as it
  goes and checks the exit rules ("Homeowner is connected to the use case but
  does no step…", EARS hints, uncovered context interactions).
- Requirements table (needs → requirements → subsystems) is clear and correct.
- Undo/redo of a manual edit worked and the file followed it.
- Baselines and the what-changed sentence work.
- The edit lock (banner, view only, Start editing, Take over) works locally.
- `--check`: the generated model is clean (119 elements, no warnings).
