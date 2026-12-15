# Test example: a vaccine carrier for outreach

A fictional product used to test the guided activities end to end with
the real assistant. It is the ground truth for the test: the "team" in
the test answers the assistant from this page and nothing else, so a
second run gives the same answers. It is not a model of a real product
or a real organization.

Written 2026-12-02 for the test run described under *Test plan*.
That run walked the seven handbook activities. The tool now starts
with Describe the project and lists Benchmark competitive products
last, as an optional activity. See
[docs/guided-activities.md](../guided-activities.md).

## The product in one paragraph

Community health workers carry vaccines from a district clinic to
villages for a one-day outreach session. Today they use a passive cool
box with ice packs, which freezes some doses and lets others warm up.
The **outreach vaccine carrier** is a backpack-sized box that keeps the
vaccines between 2 and 8 °C for a full outreach day in a hot climate. It
cools actively from a battery, charges from a solar panel or clinic mains
overnight, shows a green or red light for "the vaccines stayed in range",
and sends its temperature log over the mobile network when it has
coverage. It must be light enough to carry the last kilometre on foot,
and a district technician must be able to repair it with common tools.

System of interest: `OutreachVaccineCarrier`.
Purpose: Keeps vaccines between 2 and 8 °C for one outreach day away from
the clinic.

## 1. Identify stakeholders

Order: end users first, then who decides to buy, then the others.

| Stakeholder | Who it is | Category | Relation | Interacts |
| --- | --- | --- | --- | --- |
| HealthWorker | Community health worker who carries the box and vaccinates | customer | affected | yes |
| ClinicManager | Runs the district clinic; charges and issues the boxes, decides which to request | customer | influences | yes |
| VaccineRecipient | The child who is vaccinated; spoken for by the caregiver | customer | affected | no |
| ProcurementAgency | National agency that buys the boxes for all districts | customer | influences | no |
| PrequalificationBody | Body that must approve the box before agencies may buy it | regulatory | influences | no |
| ColdChainLogisticsOfficer | Watches the temperature records of the cold chain from the regional office | customer | supports | yes |
| ColdChainTechnician | District technician who maintains and repairs the box | other | supports | yes |
| DesignTeam | Our own team that develops the box | internal | supports | no |
| ContractManufacturer | Builds the boxes for us | other | supports | no |

Answers to the guiding questions, if the assistant asks:

- Uses or operates: HealthWorker, ClinicManager.
- Buys or decides to buy: ProcurementAgency buys; ClinicManager requests.
- Maintains: ColdChainTechnician.
- Develops: DesignTeam. Produces: ContractManufacturer.
- Sells: nobody separate; the DesignTeam sells to the agency directly.
- Verifies or validates: PrequalificationBody tests the box; the
  DesignTeam verifies it before that.
- Approves or regulates: PrequalificationBody.
- Decides in the organization: the DesignTeam's product lead; no separate
  stakeholder.
- Owns external systems: ColdChainLogisticsOfficer owns the remote
  monitoring service.
- Affected: VaccineRecipient.
- Opposes: nobody we know of.
- Speaks for those who cannot be contacted: the caregiver speaks for the
  VaccineRecipient. Write that in the VaccineRecipient's description.

Conflict to note (method B): the ProcurementAgency wants the lowest unit
price; the HealthWorker wants the lightest box, which costs more.

## 2. Define the system context

| Entity | Kind | Interaction | Direction |
| --- | --- | --- | --- |
| HealthWorker | person | Loads and takes out the vaccines, reads the status light | both |
| ClinicManager | person | Plugs the box in to charge overnight and issues it | in |
| ColdChainTechnician | person | Replaces worn parts and the battery | both |
| ColdChainLogisticsOfficer | person | Receives the temperature log | out |
| SolarPanel | system | Charges the battery | in |
| ClinicMains | system | Charges the battery at the clinic | in |
| RemoteMonitoringService | system | Receives the temperature log over the mobile network | out |
| VaccineVials | system | Are loaded, kept cold, and taken out | both |
| HotClimate | environment | Ambient heat up to 43 °C | in |
| Motorbike | environment | Carries the box on rough roads; vibration | in |

VaccineRecipient, ProcurementAgency, PrequalificationBody, DesignTeam and
ContractManufacturer do not interact with the box and are not on the
context.

## 3. Define operational scenarios

One use: `RunOutreachSession`. Lanes: ClinicManager, HealthWorker,
OutreachVaccineCarrier.

1. ClinicManager: `ChargeCarrier` (the evening before).
2. HealthWorker: `LoadVaccines`.
3. HealthWorker: `CarryToVillage`.
4. OutreachVaccineCarrier: `KeepVaccinesCold`.
5. HealthWorker: `VaccinateChildren`.
6. OutreachVaccineCarrier: `SendTemperatureLog`.

## 4. Define stakeholder needs

| Id | Stakeholder | Name | Need (why they care) | Primary need (method B) | Importance (method B) |
| --- | --- | --- | --- | --- | --- |
| NEED-1 | HealthWorker | LightEnoughToCarry | I walk the last kilometre with the box on my back, so it must not wear me out. | Easy to use in the field | 4 |
| NEED-2 | HealthWorker | SeeVaccinesAreSafe | I must know at a glance that the vaccines stayed cold, so I never give a spoiled dose. | Protects the vaccines | 5 |
| NEED-3 | VaccineRecipient | ReceivePotentVaccine | A child must receive a dose that still works. | Protects the vaccines | 5 |
| NEED-4 | ClinicManager | ReadyEveryMorning | The box must be ready for the next outreach day after one night at the clinic. | Easy to use in the field | 4 |
| NEED-5 | ProcurementAgency | EquipEveryTeam | We must equip every outreach team within the yearly budget. | Affordable to own | 3 |
| NEED-6 | PrequalificationBody | ShowColdLifeEvidence | We need evidence that the box keeps vaccines in range in a hot climate. | Protects the vaccines | 5 |
| NEED-7 | ColdChainLogisticsOfficer | LearnOfExcursions | I must learn of any temperature excursion within a day, so I can recall the doses. | Protects the vaccines | 4 |
| NEED-8 | ColdChainTechnician | RepairAtTheDistrict | I must repair the box at the district with common tools, so it is not out of service for weeks. | Affordable to own | 3 |
| NEED-9 | DesignTeam | ReuseOneCoolingModule | We want one cooling module for this box and the next model, so we develop it once. | Affordable to own | 2 |
| NEED-10 | ContractManufacturer | AssembleWithoutSpecialTools | We must assemble the box on our existing line, so we do not buy special tools. | Affordable to own | 2 |

Raw statements (method B, step "gather raw data"), if the assistant asks:

- HealthWorker: "By the third village my back hurts. The old box with ice
  is already 11 kilograms."
- HealthWorker: "I can't tell if the ice box froze the vials overnight."
- ColdChainLogisticsOfficer: "We find out about a warm box weeks later,
  when the paper log comes back."

## 5. Define system requirements

| Id | Name | Need | Requirement |
| --- | --- | --- | --- |
| REQ-1 | CarriedMass | NEED-1 | The OutreachVaccineCarrier shall have a mass of no more than 7 kg when loaded with its rated vaccine volume. |
| REQ-2 | StatusIndication | NEED-2 | The OutreachVaccineCarrier shall show whether the vaccine temperature stayed between 2 and 8 °C since it was loaded. |
| REQ-3 | HoldVaccineRange | NEED-3 | While the ambient temperature is at most 43 °C, the OutreachVaccineCarrier shall keep the vaccine compartment between 2 and 8 °C for at least 12 hours. |
| REQ-4 | OvernightCharge | NEED-4 | When connected to clinic mains for 8 hours, the OutreachVaccineCarrier shall store enough energy for 12 hours of operation. |
| REQ-5 | SolarCharge | NEED-4 | When connected to the solar panel for one day of sun, the OutreachVaccineCarrier shall store enough energy for 12 hours of operation. |
| REQ-6 | TemperatureRecord | NEED-6 | The OutreachVaccineCarrier shall record the vaccine compartment temperature at least every 5 minutes. |
| REQ-7 | ExcursionReport | NEED-7 | If the vaccine temperature leaves 2 to 8 °C, then the OutreachVaccineCarrier shall send a report within 1 hour of mobile network coverage. |
| REQ-8 | FieldRepair | NEED-8 | The OutreachVaccineCarrier shall allow the battery and the cooling module to be replaced with common hand tools. |

Deferred, with reasons:

- NEED-5 EquipEveryTeam: a unit cost target is a business decision, not
  yet a system requirement.
- NEED-9 ReuseOneCoolingModule: a design goal for the product line, not
  a property of this system.
- NEED-10 AssembleWithoutSpecialTools: a production requirement, decided
  with the manufacturer later.

## 6. Decompose the system

Elements: insulation, compartment, cooler, fan, battery, charge
controller, temperature sensor, controller, data logger, modem, status
light, housing and straps.

| Chunk | Elements | What it does | Requirements |
| --- | --- | --- | --- |
| InsulatedContainer | compartment, insulation, housing and straps | Holds the vials and keeps heat out; is carried on the back. | REQ-1, REQ-3 |
| CoolingModule | cooler, fan | Removes heat from the compartment. | REQ-3, REQ-8 |
| PowerModule | battery, charge controller | Stores energy and charges from the solar panel or the mains. | REQ-4, REQ-5, REQ-8 |
| ControlUnit | temperature sensor, controller, data logger, modem | Measures and records the temperature, runs the cooling, and sends reports. | REQ-3, REQ-6, REQ-7 |
| StatusLight | status light | Shows green when the vaccines stayed in range, red when not. | REQ-2 |

## 7. Define the interfaces

Between chunks:

| From | To | Item | Kind | Incidental |
| --- | --- | --- | --- | --- |
| PowerModule | CoolingModule | Electrical power | energy | |
| PowerModule | ControlUnit | Electrical power | energy | |
| ControlUnit | CoolingModule | Cooling command | signal | |
| InsulatedContainer | ControlUnit | Compartment temperature | signal | |
| CoolingModule | InsulatedContainer | Heat removed from the compartment | energy | |
| ControlUnit | StatusLight | In-range status | signal | |
| CoolingModule | PowerModule | Waste heat from the cooler | energy | yes |

With the context:

| From | To | Item | Kind |
| --- | --- | --- | --- |
| SolarPanel | PowerModule | Charging power | energy |
| ClinicMains | PowerModule | Charging power | energy |
| ClinicManager | PowerModule | Plugs in the charger | material |
| ControlUnit | RemoteMonitoringService | Temperature log | signal |
| ControlUnit | ColdChainLogisticsOfficer | Excursion report | signal |
| HealthWorker | InsulatedContainer | Vaccine vials in and out | material |
| StatusLight | HealthWorker | Green or red light | signal |
| VaccineVials | InsulatedContainer | The vials themselves | material |
| HotClimate | InsulatedContainer | Ambient heat | energy |
| Motorbike | InsulatedContainer | Vibration | energy |
| ColdChainTechnician | CoolingModule | Replacement parts | material |

## Methods to exercise

The test also checks choosing and changing a method (spec 0027):

- **Identify stakeholders.** Start with the guiding questions (method A).
  After the context is done, switch to *Classify and rank* (method B):
  the list is kept, and each stakeholder gets its relation. The conflict
  between price and weight goes into the descriptions.
- **Define stakeholder needs.** Start with one need or more per
  stakeholder. After the needs are done, switch to the five-step method
  of Ulrich and Eppinger: the needs are kept, and each gets its primary
  need and its importance from the table above.

## Test plan

1. A fresh local workspace, one new project named "Vaccine carrier".
2. The real assistant (the model in `.env`) through `POST /api/chat`,
   the same route the chat panel uses. The team's messages come from
   this page.
3. After each activity: `system-explorer <project> --check` must be
   clean, the activity's state must say `status: done`, and the view it
   owns must exist.
4. Every bug found is fixed with a test, and listed under *Findings* with
   what was changed.

## Findings

Run of 2026-12-02 (Claude Haiku 4.5 through the `.env` provider). All
seven activities reached `status: done`; `--check` clean with 82
elements, 8 derive links, 10 refine links, 18 interfaces, one scenario
with its view. Both method changes worked: needs to `five-step` (primary
needs, importance, and raw words kept; refine links written), and
stakeholders to `classify-and-rank` (relations, categories, and the
price-versus-weight conflict; the needs survived).

Seven defects were found and fixed; they are BUG-034 to BUG-040 in
KNOWN_BUGS.md, and spec 0029 lists each with its fix and its test. The
worst: the assistant twice claimed it had written something when no tool
ran (BUG-034, BUG-035).

## Where the work stopped (2026-12-02)

Stopped at the author's request. To continue:

1. Run `python tests/test_system_explorer.py -v` in a normal terminal.
   The agent shell of this session could not start headless Edge, so the
   112 DOM tests were skipped. Every other test passed (478 run).
2. Spec 0025 still describes method B of Identify stakeholders as
   "optional"; add a line pointing to spec 0027, which replaced that.
3. Run this example again from a new project after the fixes, to see
   whether BUG-038 (details from an earlier message) still happens with
   the new prompt rule. The harness used: a local explorer started with
   the `.env` settings, and a client that posts to `/api/chat` with the
   project id, as the chat panel does.
4. Nothing is committed. The changes are in the working tree beside the
   author's own staged changes.
