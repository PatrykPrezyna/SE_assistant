# SysML v2 Masterclass — companion repo reference

Working notes from the official companion repository of *SysML v2 Masterclass*
by Bruce Powel Douglass (Packt, ISBN 9781805127192). This file quotes only
what is in that repo. It is not a substitute for the book.

## Source

| | |
|---|---|
| Repo | https://github.com/BruceDouglass/SysML-v2-MasterClass |
| Clone | `/workspace/sysml-v2-masterclass/repo/` |
| Commit | `b1c28eea2a897daf1caac4655870524817b5cc12` (2026-10-30, author date 07:23:58 -0400) |
| License | Apache License 2.0 (`LICENSE` in the repo; GitHub `spdx_id` Apache-2.0). The LICENSE file uses the standard Apache appendix with a placeholder copyright line, not a filled-in copyright holder. |
| Contents | 189 `.sysml` files in `ch1`–`ch14`, `README.md`, `LICENSE`, and `appendix.pdf` (103 pages). |
| README | Examples are organized by book chapter and meant to be imported into CATIA System of Systems Architect 2026x (`File > Import From > SysML v2 Textual Notation`). They may need minor changes in other tools. |
| Appendix PDF | Published in this repo because the book ran long. Contains Appendix A (SysML v2 Text Notation Quick Guide), Appendix B (SysML v1 vs. SysML v2), and Appendix C (exercises). Extracted text: `notes/appendix-text.txt`. |

There is no PacktPublishing fork of this companion. The author's GitHub
account (`BruceDouglass`) is the official source named on the repo and in
SysML v2 resource lists.

## Chapter inventory

Counts are lines in the cloned files. A few files are stubs (1–3 lines):
`ch4/PredefinedRequirementsTaxonomyPkg.sysml`, `ch5/package1.sysml`,
`ch7/ISQ Elements Pkg.sysml`, `ch8/Part Relat6ions Pkg.sysml`,
`ch8/actuator_sensorPkg.sysml`, `ch10/clocksExample.sysml`.

Many chapter files end with a Cameo/CATIA view such as
`view '…' : DS_Views::SymbolicViews::gv;`. That is a tool view, not a
standard `viewpoint def`.

### ch1 — first models, packages, metadata, process sketch (4 files)

- `GreenhouseOverviewExamplePkg.sysml` (128) — greenhouse system overview
- `Model.sysml` (47) — Harmony aMBSE process as an `action def` with fork/merge
- `RealTimeMetadataExample.sysml` (69) — `metadata def` applied to parts/actions
- `package1.sysml` (45) — early part/item/attribute example

### ch2 — tutorial / first views (3 files)

- `SampleRequirements.sysml` (54) — requirements plus a standard `view def` with `expose` / `filter` / `render`, and a Cameo table view
- `SimpleModel.sysml` (20) — small part model plus a filtered tree view
- `TutorialExamplePkg.sysml` (8) — tiny tutorial package

### ch3 — language foundations (19 files)

Packages, imports, visibility, aliases, metadata, custom views, structure,
actions, states, interfaces, relations, standalone vs imported models,
`requirement def`, microwave example. Notable: `MyCustomViews.sysml`,
`MetadaDataExamplePkg.sysml`, `Requirements Pkg.sysml`,
`interfaceExamplePkg.sysml`, `package1.sysml` (use case + satisfy + verification).

### ch4 — requirements and their relations (9 files)

Derive, satisfy, verify, refinement, concerns and stakeholders, requirements
with calculations, use-case safety stop. Notable: `DerivePkg.sysml`,
`ReqRelationsPkg.sysml`, `Req Pkg.sysml`, `SatisfiesPkg.sysml`,
`VerifiesExamplePkg.sysml`.

### ch5 — use cases (19 files)

Actors, include, parameters, refinement, actions, messages, states,
safety-relevant behavior. Notable: `InfusionPumpExample.sysml`,
`UCWithActionsPkg.sysml`, `IncludeExamplePkg.sysml`,
`Authenticator Pkg.sysml`. Medical examples also include a vaporizer
(`UCWithActionsPkg`) and several account/UAV examples.

### ch6 — items, attributes, flows, concerns (11 files)

Attribute definitions, nested attributes, items vs parts, item flows,
nesting, a ventilator concern/requirement/use-case package, and
`illegalStuff.sysml` (examples of typings the book discusses as illegal or
borderline — comments in the file are sparse, so treat it as a cautionary
example, not a pattern to copy).

### ch7 — quantities, metadata, sequences (11 files)

ISQ/SI quantities, dimensionless and distance calculations, sequence and
collection operations, richer metadata packages, a radiator example, a
smart-bike package.

### ch8 — structure, ports, connections, allocations (39 files, the largest chapter)

Part def vs usage-only modeling, ports (including conjugation), interfaces,
connections and bindings, flows and messages, allocations, redefinition and
subsetting, multiplicity, individuals / “as-built”, vehicle requirements
(specialized “variant” by specialization, not a `variant` keyword), a long
motor-control spec (`MotorControl_SpecStyle.sysml`, 289 lines).

### ch9 — more architecture (12 files)

Several ch8 themes restated or extended: decomposed interfaces, vehicle
taxonomy, flight-system dependencies, allocations, subsetting and
redefinition. `DecomposedInterfaceExample.sysml` is the clearest composite
port/interface example.

### ch10 — occurrences, time, individuals, medical/drone structure (13 files)

Timeslices and snapshots, clocks/time values, individuals, mission threads,
pacemaker and anesthesia information models, heater control, drone
structure, calculation and constraint kinds.

### ch11 — actions and interactions (18 files)

`action def`, successions, control nodes (decide/merge/fork/join),
swimlanes via `perform`, `if`/`while`/`loop`, send/accept, messages vs
flows, medical gas mixer, cooling controller, greenhouse, bicycle ergo
interaction.

### ch12 — state machines (12 files)

Basic transition syntax, concurrent states, thermostat, HVAC, ping-pong,
SSR, ATM race, drone `exhibit`, trigger comparison (item vs event
occurrence).

### ch13 — constraints and calculations (8 files)

`calc def`, units, bindings, damped spring, implicit vs explicit
dimensions, side effects, constraint kinds used with requirements.

### ch14 — analysis and verification (11 files)

`analysis def`, trade studies (solar array, with and without a utility
function), cooling analysis, crane and telescope analyses, logistics,
verification cases that `verify` requirements and return a `VerdictKind`.

## Syntax cheat sheet

Snippets are verbatim from the clone, with `file:start-end` line references.
Ellipses in a heading are mine; they are not in the source.

### Packages and imports

```sysml
package ThisAndThatPkg {
    public import ScalarValues::*;
    part def Structural {
```

`ch3/ThisAndThatPkg.sysml:1-3`

```sysml
package ThisThatAndTheOther {
    public import Time::*;
    public import ScalarValues::*;
    public import SI::*;
```

`ch3/ThisThatAndTheOther.sysml:1-4`

```sysml
    private import ScalarValues::*;
```

`ch3/StandAloneExample.sysml:2` (also `ch1/Model.sysml:2`). Private import
is used 21 files / 51 times; public import is the default (152 files).

```sysml
        alias pilotFlight for MannedFlight;
```

`ch3/Requirements Pkg.sysml:14`

```sysml
    public import 'Requirements Pkg'::*;
```

`ch3/Requirements Pkg.sysml:8`

### Part def / part

Definition-based structure:

```sysml
    part def Engine {
        attribute powerOutput : PowerValue;
        attribute fuelFlowRate : MassFlowRateValue;
    }
    part def FuelTank {
        attribute capacity : VolumeValue;
        attribute currentLevel : VolumeValue;
        assert constraint {
            currentLevel <= capacity
        }
    }
    part def Vehicle {
        part engine : Engine;
        part tank : FuelTank;
    }
```

`ch8/VehicleDefPkg.sysml:5-19`

Usage-only structure (no `part def` for the vehicle itself):

```sysml
    part vehicle {
        part engine {
            attribute powerOutput : PowerValue;
            attribute fuelFlowRate : MassFlowRateValue;
        }
        part tank {
            attribute capacity : VolumeValue;
            attribute currentLevel : VolumeValue;
            assert constraint {
                currentLevel <= capacity
            }
        }
        connect tank to engine;
    }
```

`ch8/VehicleUsagePkg.sysml:6-19`

Specialization uses `:>`:

```sysml
    part def HybridVehicle :> Vehicle {
        attribute batteryCapacity : EnergyValue = 12 ['kW⋅h'];
```

`ch8/VehicleRequirements.sysml:90-91` (comment on line 89:
`/* --- Specialized variant: Hybrid vehicle --- */`)

### Attributes

```sysml
    attribute def Location {
        attribute latitude : Real;
        attribute longitude : Real;
        attribute altitude : Real;
        attribute source : LocationSource;
    }
    part def Drone {
        attribute currentLocation : Location;
```

`ch6/attributeDefsPkg.sysml:17-24`

Constrained attribute definition:

```sysml
    attribute def Age :> Integer {
        assert constraint {
            this >= 0 and this <= 120
        }
    }
```

`ch6/attributeDefsPkg.sysml:32-36`

Nested attributes and `assign` / `new`:

```sysml
        action assignGears {
            in attribute f : Positive;
            in attribute r : Positive;
            assign g := new Gearing(f, r);
            assign gearRatio := f / r;
        }
```

`ch6/NestedAttributeStructures.sysml:16-21`

### Ports, interfaces, connections

Port definition, conjugation (`~`), and connect:

```sysml
    port def CommandInterface {
        in attribute commandText : String;
        out item result : CommandResult;
    }
    part def DeviceController {
        port cmdPort : CommandInterface;
        port telemPort : ~TelemetryInterface;
    }
    part def CommandClient {
        port cmdClient : ~CommandInterface;
    }
    occurrence def SystemContext {
        part controller : DeviceController;
        part commandClient : CommandClient;
        part telemetrySensor : TelemetrySensor;
        connect commandClient.cmdClient to controller.cmdPort;
        connect telemetrySensor.telemPort to controller.telemPort;
    }
```

`ch8/ConjugatedBidirectionalPorts.sysml:11-14,19-21,23-24,29-34`

Interface as a connection contract, with `end`, `flow`, and `bind`:

```sysml
    interface def FluidInterface {
        end source : FluidPort;
        end sink : ~FluidPort;
        /* Carrier and quantity relations across the interface */
        flow source.fluid to sink.fluid;
        bind source.flowRate = sink.flowRate;
        bind source.pressure = sink.pressure;
    }
    part def HydraulicSystem {
        part pump : Pump;
        part valve : Valve;
        connection mainFlow : FluidInterface connect pump.outlet to valve.inlet;
    }
```

`ch8/InterfaceExample.sysml:16-23,38-41`

Composite (decomposed) interface:

```sysml
    port def ElectroHydraulicPort {
        port fluid : FluidPort;
        port power : PowerPort;
    }
    interface def ElectroHydraulicInterface {
        end source : ElectroHydraulicPort;
        end sink : ~ElectroHydraulicPort;
        /* Decompose into subinterfaces */
        interface fluidLink : FluidInterface;
        interface powerLink : ElectricalInterface;
        connect source.fluid to sink.fluid;
        connect source.power to sink.power;
```

`ch9/DecomposedInterfaceExample.sysml:31-42`

Untyped connect, bind, and typed `connection`:

```sysml
        connect pump to sensor;
        /* 2) Binding connection (values): valve.inletPressure == sensor.measuredPressure */
        bind valve.inletPressure = sensor.measuredPressure;
        /* 3) Regular connection (ports): pump.outlet ↔ valve.inlet */
        connect pump.outlet to valve.inlet;
        connection pl : FluidConnection connect pump.backupOutlet to valve.backupInlet;
```

`ch8/Connection Example Pkg.sysml:37-42`

### Item flows

Named flows on a system of parts:

```sysml
        /* Explicit item flows on the connectors */
        flow controlFlow : ControlSignal from controller.signalOut to actuator.signalIn;
        flow powerFlow : PowerFeed from supply.powerOut to actuator.powerIn;
        flow statusFlow : ActuatorStatus from actuator.statusOut to controller.statusIn;
        flow mechanicalFlow : ActuatorOutput from actuator.mechOut to load.input;
```

`ch6/ItemFlowPkg.sysml:51-55`

Action-owned payload flow uses `succession flow … to …`:

```sysml
        succession flow collectSample.sampleData to processData.unprocessedData;
```

`ch11/BasicAction.sysml:23`

The phrase `item flow` appears only as a comment, not as a keyword
(`ch8/MotorControl_SpecStyle.sysml:28`: `/* Power path: supply → motor (item flow) */`).
The textual construct is `flow`.

### Requirements (def, subject, constraints, satisfy, verify)

```sysml
    requirement def MassLimitationRequirement {
        doc /* The actual mass shall be less than or equal to the required mass.*/
        attribute massActual :> ISQ::mass;
        attribute massRequired :> ISQ::mass;
        require constraint {
            massActual <= massRequired
        }
    }
    requirement VehicleSpecification {
        subject vehicle : Vehicle;
        requirement <'1.1'> MaximumGrossMass : MassLimitationRequirement {
            doc /* The total vehicle mass shall not exceed 2500 kg.*/
            attribute :>> massActual = vehicle.currentMass;
            attribute :>> massRequired = 2500 [kg];
            assume constraint {
                vehicle.currentMass == vehicle.dryMass + vehicle.cargoCapacity
            }
        }
```

`ch3/MyCustomViews.sysml:19-44`

`satisfy … by …` on the satisfying part:

```sysml
    part 'Speed Demon' : Treadmill {
        satisfy requirement10 by 'Speed Demon';
        part 'Emergency Stop Button' {
            satisfy requirement11 by 'Emergency Stop Button';
        }
    }
```

`ch4/SatisfiesPkg.sysml:6-10`

Verification case whose objective verifies a requirement:

```sysml
    verification testCase1 : TestCase {
        doc /* verification test case  */
        subject systemStates;
        objective testcaseObjective {
            verify requirement3;
        }
        return verdict : VerdictKind;
    }
```

`ch4/VerifiesExamplePkg.sysml:11-17`

A fuller `verification def` in ch14 binds a measured value and uses `PassIf`:

```sysml
            return verdict : VerdictKind = PassIf(measureTempError.error <= req_tempAccuracy.maxError);
            objective verify_tempAccuracy {
                verify req_tempAccuracy;
            }
```

`ch14/RequirementsPkg_2.sysml:101-104`

### Use cases, actors, include

`use case def` with subject, actor, parameters, and a nested `action def`
(only two files in the repo use `use case def`; most use a `use case` usage):

```sysml
    use case def Authenticate {
        subject system : SecuritySystem;
        actor client : Client;
        in attribute user : String;
        in attribute pw : String;
        in attribute securityLevel : Integer;
        attribute authenticated : Boolean;
        action def ValidateUser {
            in userID : String;
            in pw : String;
            out isValid : Boolean;
        }
        action validateUser : ValidateUser;
    }
    use case def AuthenticateBiometric :> Authenticate {
```

`ch5/Authenticator Pkg.sysml:8-22`

Include:

```sysml
    use case executeFlightMission {
        subject aircraft : Aircraft;
        actor pilot : Pilot;
        /* Include relationships */
        include preFlightCheck {
            objective {}
        }
        include maintainAirSpeed {
            objective {}
        }
        objective {
            doc /* Complete the flight mission from take-off to landing. */
        }
    }
```

`ch5/IncludeExamplePkg.sysml:24-37`

Actions owned by a use case, with decide/merge and item flow (medical vaporizer):

```sysml
    use case MaintainDrugConcentration {
        subject vap : MedicalVaporizer;
        actor clinician;
        …
        first start then 'set drug concentration value';
        first 'set drug concentration value' then mergePt;
        merge mergePt;
        first mergePt then measure;
        first deliver then 'done Yet?';
        decide 'done Yet?';
        if not procedureDone then mergePt;
        if procedureDone then shutDown;
        first shutDown then done;
        succession flow measure.measuredDrugConc to adjust.measuredConc;
        succession flow adjust.commandedConc to deliver.commandedConc;
    }
```

`ch5/UCWithActionsPkg.sysml:4-6,24-34` (`…` marks omitted lines 7–23).

### Actions (no `activity` keyword)

There is no `activity` keyword anywhere in the 189 files, and Appendix A’s
quick guide has no `activity def` row. Behavior is written as `action` /
`action def`.

```sysml
    action def AcquireData {
        in attribute filterFrequency : FrequencyValue;
        out item result : DataPacket;
        /* Decomposed subactions */
        action initialize;
        action collectSample {
            in attribute filterF : FrequencyValue = filterFrequency;
            out sampleData : DataPacket;
        }
        …
        first start then initialize;
        first initialize then collectSample;
```

`ch11/BasicAction.sysml:6-14,21-22`

Decide (two styles). Named decide node with guarded successions:

```sysml
    action def DecideExample {
        attribute temp : Real;
        action coolDown;
        action heatUp;
        decide tempControl;
        first start then tempControl;
        first tempControl if temp > 25 then coolDown;
        first tempControl if temp < 15 then heatUp;
    }
```

`ch11/ControlNodes.sysml:22-30`

`if` / `else` attached to a decide node:

```sysml
        decide routeGate;
        if riskScore < 0.3 and totalValue < 1000.0 then autoApprove;
        if riskScore >= 0.3 and riskScore < 0.7 or totalValue >= 1000.0 then sendToHumanReview;
        if riskScore >= 0.7 and riskScore < 0.9 then rejectOrder;
        else callFraudDept;
        first start then evaluateOrder;
        first evaluateOrder then routeGate;
```

`ch11/ControlNodes.sysml:84-90`

Fork and join (explicit nodes):

```sysml
        fork fPrep;
        /* Control flow */
        first start then fillReservoir;
        first fillReservoir then fPrep;
        /* Forked actions start concurrently */
        first fPrep then heatWater;
        first fPrep then grindBeans;
        /* After both complete, brewing may start */
        first heatWater then brew;
        first grindBeans then brew;
```

`ch11/ControlNodes.sysml:122-131`

```sysml
        fork fAssembly;
        join jReadyForInspection;
        …
        first fAssembly then weldFrame;
        first fAssembly then tightenBolts;
        first fAssembly then applyLabel;
        /* Synchronize before inspection */
        first weldFrame then jReadyForInspection;
        first tightenBolts then jReadyForInspection;
        first applyLabel then jReadyForInspection;
        first jReadyForInspection then performQualityCheck;
```

`ch11/ControlNodes.sysml:163-175`

The same file also shows implicit fork/join: several `first A then B`
successions from one predecessor, without a `fork`/`join` node
(`ForkExampleWithoutNode`, `JoinExampleWithoutNode`).

Shorthand `if` without a decide node, and `loop` / `while`, appear in
`ch11/IfActionExample2.sysml` and `ch11/WhileLoopExample.sysml`.

`perform … by` does not appear in the repo. Swimlanes are written by
putting `perform <action>` on a **part** that performs a (possibly nested)
action defined elsewhere:

```sysml
    part aircraft : Aircraft {
        perform mainControl;
        part nav : NavSuite {
            perform mainControl.acquireIMU;
            perform mainControl.fuseNavigation;
        }
        part fcu : FlightComputer {
            perform mainControl.computeCommands;
        }
        part actuators : ActuatorController {
            perform mainControl.sendCommands;
        }
    }
    action mainControl {
        action acquireIMU;
        …
        first start then acquireIMU;
```

`ch11/FlightControlSwimlanesExample.sysml:8-27`

The same pattern, with generic names, is in `ch11/SwimlaneExample.sysml:5-25`.
No file places `perform` inside an `actor` body.

### States

```sysml
    state def ExampleStates {
        attribute guardExpr : Boolean;
        entry action startup;
        then PredecessorState;
        state PredecessorState {
            entry initialAction;
            do onGoing;
            exit exitingBehavior;
        }
        state SubsequentState;
        transition t1 first PredecessorState accept evGo if guardExpr do transBehavior then SubsequentState;
    }
```

`ch12/BasicSyntax.sysml:10-21`

A use case can contain a `state` (infusion pump):

```sysml
        state infusionBehavior {
            state Infusing {
                entry action startInfusion;
            }
            …
            transition Infusing accept evLowPower then LowPowerHandling;
            transition LowPowerHandling accept evPowerRestored then Infusing;
            transition Actions::Action::start then Infusing;
        }
```

`ch5/InfusionPumpExample.sysml:49-68`

### Allocations

```sysml
    allocation def HostAllocation {
        end behavior : Actions::Action;
        end host : Parts::Part;
    }
    allocate faultMonitor.scheduleNextTest to avionics.computer;
    allocation FaultMonExecOnCPU : HostAllocation allocate faultMonitor to avionics.computer;
    allocation FaultMonUsesLogger : ResourceAllocation allocate faultMonitor.logFault to avionics.logger;
```

`ch8/AllocationExampleSimple.sysml:24-27,33-35`

### Dependencies and traceability

Library derivation (`private import RequirementDerivation::*;`) uses a
`#derivation connection`, not a `#derivation dependency`:

```sysml
    #derivation connection {
        end #original requirement ::> 'Source Req1';
        end #derive requirement ::> 'Derived Requirement';
    }
```

`ch4/DerivePkg.sysml:9-12`

The same chapter also shows `#trace dependency`, `#refinement dependency`,
plain `dependency`, and n-way derivation:

```sysml
    metadata def <trace> Trace {
        doc /* trace is a user-redefined dependency */
        :>> annotatedElement : KerML::Root::Dependency;
    }
    …
    #trace dependency trace1 from requirement3 to requirement4;
    #refinement dependency ref1 from requirement9 to requirement7;
    #trace dependency trace4 from useCase1 to requirement1;
    …
    #derivation connection req1_derivation {
        end #original requirement ::> requirement1;
        end #derive requirement ::> requirement5;
        end #derive requirement ::> requirement6;
        end #derive requirement ::> requirement7;
    }
```

`ch4/ReqRelationsPkg.sysml:15-18,40-41,44,52-57`

Appendix B’s v1/v2 table states that v2 “does not represent trace as a
relation; use dependency instead” (`notes/appendix-text.txt`, Appendix B
comparison table).

### Views and viewpoints

Standard textual view definition (filter / render / expose):

```sysml
    view def RequirementsDiagramView :> GeneralView {
        filter @SysML::RequirementDefinition or @SysML::RequirementUsage or @SysML::ConcernDefinition or @SysML::ConcernUsage or @SysML::SatisfyRequirementUsage;
        render asTreeDiagram;
    }
    …
    view vehicleRequirementsView : RequirementsDiagramView {
        expose VehicleReqsModel::**;
    }
```

`ch3/MyCustomViews.sysml:4-7,53-55`

```sysml
    view def RequirementsDiagram;
    view myReqsView : RequirementsDiagram {
        public import Views::*;
        expose SampleRequirements::*;
        filter @SysML::RequirementUsage;
        render Views::asTreeDiagram;
    }
```

`ch2/SampleRequirements.sysml:44-50`

No file in the repo contains a `viewpoint def` or a `viewpoint` usage.
Appendix B lists the syntax as `view def / view` and `viewpoint def / viewpoint`.

### Metadata

```sysml
    metadata def RequirementInfo {
        attribute status : RequirementStatus = status::NONE;
        attribute author : String;
    }
    requirement r1 {
        doc /* this is a requirement */
        @reqInfo : RequirementInfo {
            status = status::ACCEPTED;
            author = "Bruce Douglass";
        }
    }
    requirement r2 {
        doc /* this is another requirement */
        @RequirementInfo {
            status = status::REJECTED;
            author = "Sam Owens";
        }
    }
```

`ch3/MetadaDataExamplePkg.sysml:14-31`

### Variants

There is no `variation` keyword in the repo. The only “variant” examples
are ordinary specializations, introduced by a comment
(`ch8/VehicleRequirements.sysml:89-91` and the same pattern in
`ch9/VehicleRequirements.sysml`).

### Analysis and calculations

```sysml
    calc def SumOfSquares {
        in x : Real;
        in y : Real;
        return : Real;
        x * x + y * y
    }
```

`ch13/SimpleCalcs.sysml:4-9`

Calling a calc from an action:

```sysml
        assign area := ComputeArea(width = w, height = h);
```

`ch13/SimpleCalcs.sysml:31`

```sysml
    calc def EstimateHeatLoad {
        in ambientTemp : TemperatureValue;
        in internalTemp : TemperatureValue;
        return load : HeatLoad;
        (ambientTemp - internalTemp) * 10 [W / '°C']
    }
    analysis def CoolingLoadAnalysis {
        subject cooler : CoolingSubsystem;
        return loadResult : HeatLoad = EstimateHeatLoad(ambientTemp = 35 ['°C'], internalTemp = 5 ['°C']);
        objective LoadWithinCapacity {
            require constraint NotOverloaded {
                loadResult <= cooler.coolingCapacity
            }
        }
    }
```

`ch14/CoolingAnalysisExample.sysml:9-23`

Appendix A also documents `analysis def` / `analysis` and
`verification def` / `verification` as kinds of *case*, alongside
`use case def` / `use case`, each with `subject`, `actor`, and `objective`.

### Stakeholders and concerns

The repo does not use a `*Context.sysml` package. Stakeholders appear as
`part def` types and are attached with the `stakeholder` keyword on a
`concern def`:

```sysml
    concern def 'Long Workout Concern' {
        subject Treadmill;
        stakeholder Trainer;
        stakeholder Athlete;
        attribute maxWworkoutDuration : Real;
        assume constraint {
            doc /* Trainer is in charge of Athlete's workouts */
        }
        require constraint {
            doc /* long workouts need to be supported */
            maxWworkoutDuration >= 6 [h]
        }
    }
```

`ch4/Req Pkg.sysml:32-43`

```sysml
    concern def 'Ventilation Safety Concern' {
        subject Ventilator;
        stakeholder Hospital;
        actor Clinician;
```

`ch6/ReqConcernUCExamplePkg.sysml:26-29`

`stakeholder` occurs in only those two files (4 occurrences). Requirements
in the same packages sometimes use `actor` rather than `stakeholder`
(e.g. `actor Clinician` on `'Maintain Tidal Volume'`,
`ch6/ReqConcernUCExamplePkg.sysml:16`).

## How this compares with SE_assistant conventions

SE_assistant conventions referred to here: stakeholders as `part def` in a
`*Context.sysml` (or generated `stakeholders.sysml`); `use case def` with
`actor` usages; actions owned by the use case; traces as
`#derivation dependency` plus a `stakeholder` feature on requirements; no
`activity` keyword; `perform … by` invalid; swimlanes as
`perform 'Step';` inside `actor x : X { … }`.

| Topic | Book repo | SE_assistant |
|---|---|---|
| `activity` keyword | Never used (0 files). Behavior is `action` / `action def`. | Same: no `activity` keyword. |
| `perform … by` | Never used (0 files). | Same: treated as invalid. |
| Swimlanes | `perform <action>` on a **part**, often `perform parentAction.nestedStep`. The orchestrating action usually lives at package level, not inside the performer. | `perform 'Step';` inside an **actor** body. |
| Stakeholders | `part def` types, attached with `stakeholder` on a `concern def` (rare). No `*Context.sysml` pattern. Requirements sometimes use `actor` for the same people. | `part def` per stakeholder in a context/stakeholders package, usually specializing Customer / Internal / Regulatory. Requirements use a `stakeholder` feature (`stakeholder surgeon : Surgeon;`). The keyword on the requirement matches the book’s concern feature; the context-package layout does not. |
| Use cases | Mostly `use case Name { … }` usages. `use case def` appears in only 2 files (`ch5/Authenticator Pkg.sysml`, `ch5/SafetyRelevantExample.sysml`). | Prefer `use case def` with `actor` usages. Both are valid SysML v2; the book just uses usages more often. |
| Actions owned by the use case | Yes, when the use case has a scenario: `ch5/UCWithActionsPkg.sysml` is the clean example. Some use cases exhibit a `state` instead (`ch5/InfusionPumpExample.sysml`). | Same preferred pattern. |
| Traces / derivation | `#derivation connection` from the `RequirementDerivation` library, with `#original` and `#derive` ends (binary or n-way). Also `#trace dependency` and `#refinement dependency`. No `#derivation dependency` appears. | `#derivation dependency` for traces. That exact form is not in this repo; the library form is `#derivation connection`. |
| Naming | Frequent quoted names with spaces (`'Microwave Oven'`, `'Set Treadmill Speed'`). | UpperCamelCase definitions, lowerCamelCase usages, no spaces. |
| Views | Mix of standard `view def` + `expose`/`filter`/`render`, and many Cameo `DS_Views::SymbolicViews::gv` lines. No `viewpoint def` example. | Explorer views are a tool construct on top of the model, not these textual `view def`s. |
| Libraries | Heavy `public import` of `ScalarValues::*`, `SI::*`, `ISQ::*`, plus `RequirementDerivation::*`, `VerificationCases::*`, `Views::*`. | Models are kept smaller and often avoid these libraries unless needed. |

Other book patterns that SE_assistant does not yet treat as first-class
(see `ideas-for-se-assistant.md`): `state def`, `analysis def` / `calc def`,
`verification` cases, `allocation`, ports/interfaces, `include`,
`concern def`, metadata `@` tags, timeslices/snapshots, send/accept
messages.

## Pointers

- Full clone: `/workspace/sysml-v2-masterclass/repo/`
- Appendix text extract: `/workspace/sysml-v2-masterclass/notes/appendix-text.txt`
- Curated copies (Apache 2.0, unchanged): `/workspace/sysml-v2-masterclass/examples/`
- Ideas for the tool: `/workspace/sysml-v2-masterclass/notes/ideas-for-se-assistant.md`
