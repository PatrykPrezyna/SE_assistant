# Review of the day care vacuum cleaner model (2026-12-15)

Project: projects/p20261209163859-d51b ("Vaccum Cleaner", renamed in the UI to "Day Care Vacuum Cleaner").
Tool: System Explorer from main at cbb70e0, run locally (workspace mode, no GitHub push, SYSTEM_EXPLORER_NO_GIT=1),
AI assistant on Claude Haiku 4.5 through the Parley endpoint. All changes were made through the web UI and the
chat panel, driven with headless Playwright, as a user would. No app code was changed.
The reviewer's name in the project's people list is "Grok Bot review".

## 1. Findings before the changes

State on main: 7 of 8 Activities done; Define the interfaces open (1 of 2 exit rules, 8 open points);
Benchmark competitive products open (3 of 4 exit rules). Overview: 4 of 16 requirements not satisfied by an element.

Completeness
- Define the interfaces: no subsystem carried the interactions with CleaningPersonnel, Teacher,
  FacilityTechnician, ServiceTeam, Storage, Hallway, Toys and Shelves.
- REQ-13 to REQ-16 had no satisfying element.
- No subsystem for power (battery, charging) although ChargingStation is in the context, no part that can
  put toys on shelves although the scenario CleanClassroom has "Bring to shelf", and no communication part
  although the MaintenanceApp receives status data.
- Scenario CleanClassroom: lanes CleaningPersonnel and Toys had no steps. LearnEnvironment: lane Classroom empty.
- Teacher had only one need although the description names noise and safety. No need for putting toys away,
  which is the distinctive function of the product.
- Benchmark: no robot product among the competitors; NEED-13 unrated.

Consistency and naming
- Stakeholder "ShoolDirectors" (typo, plural for a role).
- Project name "Vaccum Cleaner"; package still called NewProject with the placeholder doc
  "A new project. Say what the system is..."; leftover placeholder file NewProjectContext.sysml.
- System doc was the placeholder "System of interest named in the stakeholder register. Later activities add its structure."
- Interface CleaningMechanism -> ControlSystem "Control signals to start/stop..." pointed the wrong way.

Traceability
- Satisfy relations were copied from each subsystem to all of its components, e.g. every component of
  ControlSystem claimed REQ-6, REQ-7, REQ-11 and REQ-12. The trace was therefore not informative.
- REQ-6 (quick parts change) and REQ-7 (quarterly maintenance) were on ControlSystem instead of the cleaning parts.

Requirement quality (not verifiable as written)
- REQ-2 "90% efficiency", REQ-6 "intuitive", REQ-11 "cost-effective", REQ-12 "reduce teacher workload by 50%".

## 2. Changes made (all through the UI or the assistant)

- Renamed ShoolDirectors -> SchoolDirector (assistant). Restored its description and the wording of its five
  needs, which the rename had dropped or reworded (see tool bugs).
- New needs: NEED-10 QuietOperation (Teacher), NEED-11 SafeAroundChildren (Teacher), NEED-12 ToysPutAway (CleaningPersonnel).
- New requirements: REQ-17 QuietOperationLevel (<= 55 dB(A) in quiet mode), REQ-18 ChildProximityStop
  (stop within 0.5 s at 0.3 m, <= 0.3 m/s with people present), REQ-19 ToyReturn.
- Reworded REQ-2 (>= 90% test dust pick-up, IEC 62929), REQ-6 (< 5 min to empty bin and change filter
  and brushes), REQ-11 (<= 600 EUR per classroom and year), REQ-12 (cleans outside teaching hours without teacher action).
- Decomposition: new subsystems PowerSystem (Battery, ChargingContacts, PowerManagement) and ToyHandling
  (GripperArm, ObjectTray); new component WirelessModule in ControlSystem. Now 6 subsystems, 19 components.
- Satisfy relations rewritten per part; all 19 requirements are satisfied by at least one element.
- Interfaces: the 8 open context interactions assigned to subsystems; ChargingStation moved to PowerSystem
  (Charging current, energy); new internal interfaces (power to three subsystems, ControlSystem -> ToyHandling,
  DetectionSystem -> ToyHandling); wrong-way interface replaced by ControlSystem -> CleaningMechanism
  "Start and stop commands". 10 internal and 14 external interfaces.
- Scenario CleanClassroom: new step ReviewCleaningReport for CleaningPersonnel after UploadReport.
- Benchmark: added ConsumerRobotVacuum and CommercialCleaningRobot with description and lesson.
- Describe the project: description rewritten; the system doc set in the Context view (Edit dialog).
- Project renamed to "Day Care Vacuum Cleaner" (rename dialog).
- Views: attributes hidden in Stakeholders, Context and Traceability; Stakeholders, Context, Decomposition
  (components in columns under their subsystem), Interconnections and Traceability rearranged by hand.

State after: all 8 Activities and the optional Benchmark done; system-explorer --check: 149 elements, no warnings.
Still open on the overview: 19 of 19 requirements have no verification (no Activity covers verification).

## 3. Open points left for Patryk

- Toys lane (CleanClassroom) and Classroom lane (LearnEnvironment) stay, because a lane cannot be removed (bug 4).
- The internal stakeholders ProductManager, MechanicalEngineer and SoftwareEngineer have no needs.
- The benchmark mixes two Methods: the two old products carry 1-5 ratings, the two new ones none (bug 5).
- Package NewProject and NewProjectContext.sysml keep their placeholder names and doc.
- External interface items were written in lower case by the assistant ("start and stop commands ...").

## 4. Tool bugs and limitations found

1. Renaming a stakeholder through the assistant deletes and re-adds it: the description is lost and the
   texts of its needs are rewritten by the language model. It also migrated the register (process/stakeholders.yaml
   and the other registers were deleted, "Relation:" moved into an enum attribute) without telling the user.
2. Reversing the direction of an interface through the assistant added a new interface and kept the old one.
3. The assistant rewrote the descriptions of existing subsystems and components while adding new ones, without being asked.
4. A swimlane cannot be removed: the assistant says it did it but the lane stays; in the activity view the
   Delete button is disabled for a selected lane.
5. Benchmark: the methodology says there is no rating scale and the assistant refuses to rate, but the
   CompetingProduct doc in benchmark.sysml describes satisfies<Need> ratings from 1 to 5 and two products carry them.
   The lesson string is drawn on one line and overflows its box.
6. Describe the project writes the overview summary, not the doc of the system part; process/description_state.yaml has system: "".
7. New needs get both a doc and a statement attribute with the same text; with attributes shown, the
   Stakeholders view prints each new need twice and in a very wide box. Old needs have only the doc.
8. The ?view= URL parameter is ignored after the "Who is working on this project?" dialog; the page opens on the overview.
9. The assistant sometimes reports a change ("Done", "renamed everywhere") that the files do not show, and
   sometimes ends a turn with "Need a detail before changing the diagram" without a question.
10. The Traceability view does not contain ServiceTeam and its five needs, and they cannot be added (tree checkbox
    disabled, "not in this view"). REQ-8, 9, 10, 13 and 14 therefore show no origin in that view.
11. The dot grid cannot be hidden in the UI (screenshots needed CSS injected in the browser), and there is no automatic layout:
    new elements are placed on top of existing ones (NEED-11 over NEED-7a, REQ-18 over REQ-5).
12. GET /auth/me returns 404 on every local page load (console error).
