# Book notes: Chapters 11–14

Condensed study notes from *SysML v2 Masterclass* (private O'Reilly extract in
`book-text/ch11.c.txt`–`ch14.c.txt`). Line numbers refer to those files. Some
code lines were re-wrapped by `pdftotext`; quotes below are unwrapped to match
the companion repo where the same example exists (`repo/ch11`–`ch14`).

These four chapters are the most relevant remaining material for SE_assistant's
activity, state, analysis, and verification work.

---

## Chapter 11 — Actions and Behavioral Modeling

Actions are "the foundation of all behavioral modeling in SysML v2." An action
is "a kind of occurrence with temporal extent"; "structural elements such as
parts perform it." Functional model aspects (requirements, use cases) are
*declarative*; actions and states are *imperative* — they say not only what is
true but how it becomes true. (`ch11.c.txt` ~5–19)

There is no `activity` keyword. Behavior is `action` / `action def`.

### Declaring an action vs performing one

A plain action models *what happens* in the enclosing context; the performer
is implicit (the owner). Sequence it with `first … then …` and control nodes.

```sysml
      action a : AcquireData;
```

A **perform action** models *who performs what*. "The performed action must
occur during the lifetime of the performer." It is "the SysML v2 replacement
for SysML v1's CallBehaviorAction combined with a swimlane." (`ch11.c.txt`
~286–290)

Named form (reference subsetting):

```sysml
      perform action maintainClimate references climate.regulate;
```

Shorthand / unnamed:

```sysml
      perform navigationSystem.flyToPosition;
```

(`ch11.c.txt` ~308, 320). "Use `perform action` when: you want to declare that
a structural element (a part, system, or subcomponent) performs a specific
behavior; … you want to model the responsibility mapping typical of a
swimlane." Inside an `action def`, use plain `action` declarations for internal
flow; reserve `perform` for cross-context responsibility. (`ch11.c.txt` ~368–379)

There is still no `perform … by`.

### Successions vs flows vs succession flows

"A flow identifies what moves and between which features; a succession
identifies temporal order." (`ch11.c.txt` ~615–616)

- `first A then B;` — order only
- `flow` — transfer, not by itself order
- `succession flow from mix.slurry to strain.slurry;` — **both** transfer and
  order (`ch11.c.txt` ~819–828, 899)

Guards go on successions: `first getTemp if temp > 25 then Cool;`
(`ch11.c.txt` ~1740–1745)

### Control nodes: merge, decide, fork, join

"SysML v2 defines four fundamental control nodes: merge, decide, fork, and
join. … They do not carry data items or values; they simply determine when
and how execution proceeds." (`ch11.c.txt` ~1658–1663)

**Merge:** unites *alternative* paths. "It allows the next action to start as
soon as any one of its incoming paths completes." "Omitting a merge when
multiple successions point to the same target creates synchronization
behavior, where all preceding actions must finish before the successor can
start." (`ch11.c.txt` ~1667–1672). Merge is also the usual way to loop back
(`first publishPosition then m;` after `first start then m;`).

**Decide:** one incoming succession, one or more guarded outgoing ones;
"selects at most one outgoing path." Conditions are written *on the
successions* with `if`, not on the decide node. Two styles (`ch11.c.txt`
~1748–1768):

```sysml
      decide riskGate;
      first evaluateRisk then riskGate;
      first riskGate if riskScore < 0.3 then autoApprove;
      first riskGate if riskScore >= 0.3 and riskScore < 0.7 then manualReview;
      first riskGate if riskScore >= 0.7 then rejectOrder;
```

```sysml
        decide routeGate;
               if riskScore < 0.3 and totalValue < 1000.0 then autoApprove;
               if riskScore >= 0.3 and riskScore < 0.7 or totalValue >= 1000.0 then sendToHumanReview;
               if riskScore >= 0.7 and riskScore < 0.9 then rejectOrder;
               else callFraudDept;
```

Guard evaluation (`ch11.c.txt` ~1822–1836):

- Exactly one true guard: that branch runs.
- More than one true: "nondeterministic — exactly one of the true branches is
  chosen, but you cannot predict which. This is a defect in your model."
- None true: if there is an `else` succession it is taken; otherwise "the
  behavior will become stuck at the decide node."

You can often omit a named decide and write guarded successions directly; the
book treats that as a style choice for decisions (unlike merge, where omitting
the node *does* change semantics).

**Fork:** "concurrency does not require a fork node; any action may have
multiple successors, all of which may execute concurrently once the preceding
action completes. The fork node is therefore optional: it does not change
execution semantics, but it clarifies intent." (`ch11.c.txt` ~1879–1883)

**Join:** "whenever multiple actions feed into the same successor, that
successor will not begin until all incoming predecessors have completed. The
join node, therefore, does not change behavior but can improve clarity."
(`ch11.c.txt` ~1999–2001)

Clean examples: `repo/ch11/ControlNodes.sysml` (and `examples/ch11/`).

Cameo note: "Cameo Systems Modeler renders merge and join nodes with a small
filled diamond inside the diamond symbol. The standard SysML v2 graphical
notation uses an unfilled diamond." (`ch11.c.txt` ~1708–1711)

### Swimlanes = `perform` on parts

"Swimlanes are a graphical convention for clarifying who performs what. …
Conceptually, a swimlane corresponds to a perform action statement in textual
notation." Per the spec (§ 7.11.1), a swimlane "represents one or more
perform actions owned by the classifier of the lane." (`ch11.c.txt` ~2110–2121)

"Swimlanes do not have standalone semantics; they are a visual shorthand for
the underlying perform relationships. … In textual SysML, the same information
is captured through perform actions, so swimlanes are purely a diagrammatic
aid, not an additional modeling construct." (`ch11.c.txt` ~2195–2203)

The book's flight-control example (unwrapped to match
`repo/ch11/FlightControlSwimlanesExample.sysml`):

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
        action fuseNavigation;
        action computeCommands;
        action sendCommands;
        first start then acquireIMU;
        first acquireIMU then fuseNavigation;
        first fuseNavigation then computeCommands;
        first computeCommands then sendCommands;
        first sendCommands then done;
    }
```

The orchestrating action lives at package level; nested parts `perform`
`parentAction.step`. This is the form SE_assistant should recognize, in
addition to its actor-body `perform` convention.

### Send and accept

"A send action transmits something outward from the performer. … An accept
action receives or waits for such an occurrence." Valid in both action flows
and state transitions. Payloads may be items, flows, or messages.
(`ch11.c.txt` ~1276–1290)

```sysml
                part def Sensor {
                    port pDataOut;
                      action senseAndSend {
                              item reading : SensorMeasurement =
                                new SensorMeasurement(value = 42.0, units = "°C");
                              send reading via pDataOut;
                      }
                }
                part def Controller {
                      port pSensorIn;
                      action waitAndProcess {
                          item processed : SensorMeasurement;
                              action getMeasurement accept received : SensorMeasurement via pSensorIn;
                              action update { ... }
                              first getMeasurement then update;
                      }
                }
```

(`ch11.c.txt` ~ SendAcceptExample; also `repo/ch11/SendAcceptExample.sysml`)

Messages vs flows are distinguished later in the chapter (Table 11.8):
messages are communicative events; flows may be tangible or abstract
transfers. SysML v2 does not keep v1 "interactions" as a separate construct;
"interactions are modeled directly using actions, flows, and messages."
(`ch11.c.txt` ~2210)

---

## Chapter 12 — State Machines

"A state is formally a kind of action, but conceptually it represents a
condition of existence, not a flow-of-control step." A state machine captures
states, event-driven transitions, entry/exit/do/transition actions, and
hierarchical and concurrent organization. (`ch12.c.txt` ~24–34)

The author notes that v2 "simplifies" v1 Harel statecharts (some
pseudostates removed) but "retains much of the essential power."
(`ch12.c.txt` ~11–16, 106+)

### Basic syntax

There is **no initial pseudostate**. After an entry action, use `then
FirstState;`. If there is no entry action: `first start then FirstState;`
(`ch12.c.txt` ~257–271)

```sysml
      package BasicSyntax {
             private import ScalarValues::*;
             item def evGo;
             action startup;
             action initialAction;
             action exitingBehavior;
             action onGoing;
             action transBehavior;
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
      }
```

(`ch12.c.txt` ~205–225; companion `repo/ch12/BasicSyntax.sysml` is a close
variant). Transition parts, in order: `first <source> accept <event> if
<guard> do <effect> then <target>`.

Entry runs once on entering the state; do runs while the state is active and
may be interrupted; exit runs on leaving; transition effects run as part of
the run-to-completion (RTC) step. (`ch12.c.txt` ~1697–1710, 394)

### Time events: `accept after`

```sysml
                        transition periodicCheck
                              first Monitoring
                              accept after healthCheckPeriod [s]
                              then Monitoring;
```

(`ch12.c.txt` ~1397–1401). Also `accept after 5 [s]` (`ch12.c.txt` ~1368,
1450). Timed transitions are used extensively in the chapter's pacemaker /
"Cardionada" example.

### Exhibit states

"An exhibit state … allows a part to execute a state machine usage that is
defined elsewhere." Analogous to `perform action`, but for a whole state
machine. "When the part enters a state annotated with an exhibit clause, it
begins executing that referenced state machine, runs it for as long as the
state remains active, and terminates it upon exiting the state."
(`ch12.c.txt` ~1286–1290)

```sysml
                  exhibit flightModes: FlightModes {
                        in controller = flightController;
                  }
```

(`ch12.c.txt` ~1401–1403; `repo/ch12/DroneExhibitExample.sysml`). Exhibited
behavior is referential, not composite: it does **not** automatically inherit
the exhibiting part's `localClock`. Relative-time triggers in the exhibited
machine use that machine's own temporal context (defaulting to the universal
clock unless a clock is bound). (`ch12.c.txt` ~ A note on timing)

### Parallel (AND) states

"Parallel (AND) states introduce concurrency: multiple regions are active
concurrently, each with its own states and transitions." (`ch12.c.txt` ~2054;
examples in `repo/ch12/ConcurrentStates.sysml`,
`ConcurrentLightStates.sysml`). State machines of different parts
collaborate with `send` / `accept`. (`ch12.c.txt` ~2066)

SE_assistant currently skips `state` in the explorer. This chapter is the
natural source for a state-machine view: `state def`, entry/do/exit,
`transition … accept … if … do … then`, `accept after`, `exhibit`, and
concurrent regions.

---

## Chapter 13 — Calculations (brief)

Calculations (`calc def` / `calc`) are functions from inputs to a return
value, used by constraints, analyses, and verification. The book covers
units, operators, collections, and tool representations (`rep language
"Groovy"` appears in examples). Prefer `repo/ch13/SimpleCalcs.sysml` and
`DampedSpringExample.sysml` for exact syntax. Analysis *cases* that *use*
calculations are chapter 14.

---

## Chapter 14 — Cases (analysis, trade studies, verification)

A case is "a specialization of a calculation" plus an evaluation context:
assumptions, inputs, acceptance criteria, and a result that meets an
objective. Distinct from use cases (chapter 5): "they are not behavioral
stories about system operation; they are analytical structures."
(`ch14.c.txt` ~10–43)

Kinds: generic cases; **analysis cases**; **trade studies** (a specialization
of analysis cases); **verification cases**. (`ch14.c.txt` ~48–52)

### Analysis cases

"The defining feature of an analysis case is that the objective evaluates the
result produced by the case itself." (`ch14.c.txt` ~ discussion after
CoolingLoadAnalysis)

```sysml
               analysis def CoolingLoadAnalysis {
                   subject cooler : CoolingSubsystem;
                   return loadResult : HeatLoad =
                       EstimateHeatLoad(ambientTemp = 35['°C'], internalTemp = 5['°C']);
                   objective LoadWithinCapacity {
                           require constraint NotOverloaded {
                               loadResult <= cooler.coolingCapacity
                           }
                      }
               }
```

(`ch14.c.txt` ~499–509; `repo/ch14/CoolingAnalysisExample.sysml`). Especially
close to SE_assistant's cooling-device work.

### Trade studies

"A trade study computes a value for each alternative, compares them, and
identifies the alternative that best satisfies a stated comparison criterion.
… The subject of the analysis is now a set of alternatives, the result is the
chosen alternative." Framework: `TradeStudies` package of the Analysis Domain
Library. (`ch14.c.txt` ~727–738)

Workflow (Figure 14.2 / "How to perform trade studies"): understand the
mission, generate alternatives, define criteria and weights, evaluate, select
by a measure of effectiveness.

```sysml
                 analysis arraySelectionStudy : TradeStudy {
                     subject candidates :> solarArray = (arrayA, arrayB, arrayC);
                     attribute powerWeight : Real = 0.5;
                     attribute massWeight : Real = 0.3;
                     attribute costWeight : Real = 0.2;
                     ...
                     objective : MaximizeObjective {}
                     calc :> evaluationFunction {
                         in sarray :> solarArray;
                         return score : Real =
                             ComputeWeightedObjectiveScore(...);
                     }
                 }
```

(`ch14.c.txt` ~1017–1045; fuller file
`repo/ch14/SolarArrayTradeStudyExampleWithUtility.sysml`). Guidance: keep
weights as attributes of the `TradeStudy` usage and keep assumptions
explicit.

### Verification cases

Verification cases "formally check whether the system satisfies requirements"
and return a `VerdictKind`. `verify` lives in the case **objective**.
`PassIf(...)` turns a Boolean into a verdict. A top-level case can aggregate
subordinate cases (`ch14.c.txt` ~1120, 1580–1740;
`repo/ch14/RequirementsPkg_2.sysml`):

```sysml
    verification def VerifyEnvMonitor :> VerificationCase {
        subject sut : EnvMonitor;
        return verdict : VerdictKind = tempAccuracyCase.verdict == VerdictKind::pass and responseTimeCase.verdict == VerdictKind::pass;
        verification tempAccuracyCase : VerificationCase {
            @VerificationMethod { kind = VerificationMethodKind::test; }
            ...
            return verdict : VerdictKind = PassIf(measureTempError.error <= req_tempAccuracy.maxError);
            objective verify_tempAccuracy {
                verify req_tempAccuracy;
            }
        }
    }
```

"Each requirement has its own verification case" and "a larger verification
case aggregates the results." This scales "to dozens or hundreds of
verification cases." (`ch14.c.txt` ~1728–1740)

---

## Pointers

- `book-text/ch11.c.txt` … `ch14.c.txt`
- Matching examples: `examples/ch11/`, `ch12/`, `ch13/`, `ch14/` and `repo/`
- Related earlier notes: use-case-owned actions in `notes/book-ch03-05.md`
  (ch5); `calc def` preview in ch3 / ch13.
