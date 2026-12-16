# Book notes: Chapters 3–5

Condensed study notes from *SysML v2 Masterclass* by Bruce Powel Douglass
(Packt, ISBN 9781805127192). Source text: the user's O'Reilly extract in
`book-text/ch3.c.txt`, `ch4.c.txt`, `ch5.c.txt`. Private reference only; not
for redistribution.

Line numbers refer to those cleaned chapter files. Code is quoted exactly
from the book text (whitespace in a few long lines may be lightly tidied).
Companion-repo copies of the same examples are under `repo/` and
`examples/`.

---

## Chapter 3 — Major Features of SysML v2

This chapter is the language map: KerML foundation, text-first notation,
definition vs usage, and a tour of the constructs later chapters deepen.

### Text first; diagrams are views

"SysML v2 is primarily a text-based language that has some optional graphical
representation." "It is important to understand that the textual notation is
the ground truth. The graphical notation, while true, is a subset of what is
represented in the text." (`ch3.c.txt` around the Textual notation section,
~140–141)

Declaration form:

```
<keyword> ['<' optional short name '>'] name ';'
```

or a body in `{ }`. A semicolon is required for an empty body and must not
follow a closing `}`. (`ch3.c.txt` ~142–157)

```sysml
part def Sensor; // semicolon required here
part def Sensor {
    attribute measuredValue: Real;
    action measure;
} // semicolon not allowed here
```

### Definition vs usage

"Whether it is a part, an action, or a requirement, in SysML v2, the
definition of an element uses the keyword def. The absence of that keyword
means the element being described is a usage." (`ch3.c.txt` ~47)

```sysml
    part LeftRudder : Rudder;
    part def Rudder {
        attribute controlAngle : Real;
    }
```

(`ch3.c.txt` ~50–54)

### Item vs part vs attribute

"The primary distinction is one of agency: a part can perform behaviors and
form the structure of the system, while items are things that are acted upon.
… Attributes are data values typically owned by items, parts, or larger
attributes." (`ch3.c.txt` ~382)

Three questions from the book: what stuff is acted upon? → item. Where does
it sit and act in a larger system? → part. What scalar facts describe it? →
attribute.

### Reserved keywords

The book lists reserved words and says "Avoid naming any of your user
elements with these terms." The list includes `assert`, `assume`, `require`,
`perform`, `include`, `stakeholder`, `viewpoint`, `variant`, `variation`, and
`by`. It does **not** include `activity`. (`ch3.c.txt` ~242–243)

### Constraints, calculations, requirements, cases

A constraint is a logical predicate; a calculation (`calc def`) maps inputs
to a return value. Requirements and cases are previewed here and fully
treated in chapters 4 and 5 / 14.

A case "is defined relative to a specified subject" and "can also own an
objective, modeled as a requirement usage." Specialized kinds: analysis,
verification, and use cases. A verification case returns a verdict of Pass,
Fail, Inconclusive, or Error. (`ch3.c.txt` ~838–843)

Microwave sketch (use case + analysis + satisfy):

```sysml
    use case CookFood {
        subject 'Microwave Oven';
        objective {
            doc /* The microwave should cook food  */
        }
        actor microwaveCook : User;
        actor powerSupply : WallPower;
        dependency R1 from CookFood to SetPowerReq;
    }
```

(`ch3.c.txt` ~872–880; full package also in `repo/ch3/package1.sysml`)

### Views vs Cameo

"A viewpoint in SysML v2 represents an area of concern for a model. … A view
presents model information that addresses a specific viewpoint." Standard
view types include General View (`gv`), Interconnection (`iv`), Action Flow
(`afv`), State Transition (`stv`), Sequence (`sv`), Case (`cs`), tables
(`grv`), and others. (`ch3.c.txt` ~1355–1368)

What appears in a view: `expose` (candidates), `filter` (narrow), `render`
(how it is drawn). (`ch3.c.txt` Table 3.6)

Cameo/CATIA Magic 2026x implements views through `DS_Views`. "A name
beginning with `DS_Views::` therefore signals a Cameo-specific
implementation choice, not a portable SysML v2 library name." Prefer
`StandardViewDefinitions::gv` (etc.) in portable models; the book's figures
use `DS_Views::SymbolicViews::gv`. (`ch3.c.txt` ~ Standard views and
tool-specific implementations)

Expose forms: `expose X;`, `expose X::*;` (nonrecursive), `expose X::**;`
(deep), `expose X::*::**;` (recursive contents, not X itself). (Table 3.7)

Library imports used throughout the book:

```sysml
private import ScalarValues::*; // primitive types such as Real
private import SI::*;
private import ISQ::*;
```

(`ch3.c.txt` ~18–27)

---

## Chapter 4 — Requirements

Requirements in SysML v2 are "constraints with explicit structure (subject,
documentation, assumptions, and required constraints)," not just labeled
text. A requirement *usage* is "what we normally think of as an actual
requirement." (`ch4.c.txt` ~3, 215)

Standard library kinds (optional taxonomy): Functional, Physical,
Performance, Interface, and Design (`RequirementCheck` specializations).
Taxonomy is "at most, a secondary concern. The primary concern is the
development of a good set of requirements (that is, requirements usages)."
(`ch4.c.txt` ~209–214)

Stakeholder requirements say *why* the system is needed; system requirements
say *what* properties are necessary; design says *how*. (`ch4.c.txt` ~91)

An objective inside a case "is really a requirements usage," but a business
objective is not itself a testable system requirement (Table 4.4).

### Modal verbs in requirement text

"In common usage, shall indicates a normative requirement against which the
system will be verified; should indicates a nonmandatory but desirable goal
or property; will indicates a statement of fact that will not be verified,
often a statement of expectation of actor behavior; may indicates an optional
provision without stating a recommendation for inclusion." (`ch4.c.txt` ~95)

### Quality properties and EARS

A requirement "should be a clear, unambiguous, valuable, singular, testable
statement of need": Clear, Unambiguous, Valuable, Single, Achievable,
Testable. SMART is mentioned as a related acronym. (`ch4.c.txt` ~100–107)

**EARS** (Easy Approach to Requirements Syntax, Alistair Mavin), extended by
the author with QoS:

```
While <optional pre‑condition>, when <optional trigger>, the <system name> shall <system behavior> with <quality of service>
```

Example: "While the door is closed, when the cook button is pressed, the
microwave oven shall emit microwaves within 1mW/cm2 of the commanded power
for the specified cooking duration ± 0.5 seconds." (`ch4.c.txt` ~108–110)

Other EARS forms (`ch4.c.txt` ~112–115):

- Simplified: `The <system name> shall <system behavior> with <quality of service>`
- State-driven: `While <precondition state(s)>, the <system name> shall …`
- Optional feature: `Where <feature is included>, the <system name> shall …`
- Unwanted behavior: `If <trigger>, then the <system name> shall …`

### Table 4.3 — rules for good requirements (guidelines)

Quoted purpose of each rule (`ch4.c.txt` ~117–176):

| Guideline | Point |
|---|---|
| Use good sentence structure | Consistent, structured format (EARS). |
| Use active voice | "The entity performing the action is the subject of the sentence." |
| Use defined terms | Glossary / defined acronyms. |
| Enumerations | Name finite values; avoid "Error code 17." |
| Always include units | For numeric values. |
| Always state extents for quantities | Permissible range. |
| Always state required accuracy | "How close is close enough." |
| State timeliness when appropriate | How long the action may take. |
| Avoid conjunctions | `and` / `or` often means two requirements; split them. |
| Avoid temporal indefinites | "eventually, until, before, when, after, as, once, earliest, latest, instantaneous, simultaneous, while, and at last are ambiguous and not verifiable" — use a measured time instead. |
| Avoid absolutes | e.g. not "24/7 availability"; give a measurable availability. |
| Never say never | "Avoid the use of negatives. … State the requirement in a positive way." |
| Avoid escape clauses | If a violation is permitted, state the conditions explicitly. |

Most common defects: "ambiguity, completeness, and testability," and stating
objectives where a requirement is needed. (`ch4.c.txt` ~179)

### Requirement properties

Useful properties: documentation (`doc`), subject (exactly one), actors,
stakeholders, concerns, parameters, attributes, constraints. Short names use
angle brackets: `requirement <req10> 'Set Treadmill Speed'`. (`ch4.c.txt`
~201–208, 418–424)

**Subject:** "A requirement can have only a single subject."
(`ch4.c.txt` ~433)

**Actors** "are distinguished parameters" and "need not be humans; they can
be external systems." A requirement may have multiple actors.
(`ch4.c.txt` ~436)

**Stakeholders** "need not directly interact with the system of concern.
Nevertheless, they care about the system." Normally humans or organizations;
can be typed by part definitions; a requirement can have multiple
stakeholders. (`ch4.c.txt` ~440)

**Concerns:** "A concern models stakeholder interests by defining required
constraints that must be satisfied. … It is defined using the concern
keyword instead of requirement, but it follows the same structure as a
requirement." (`ch4.c.txt` ~442–443)

```sysml
   concern def 'Long Workout Concern' {
        subject treadmill : Treadmill;
        stakeholder Trainer : Person;
        stakeholder Athlete : Person;
        attribute maxWorkoutDuration: DurationValue;
        assume constraint {
            doc /* Trainer is in charge of Athlete's workouts */
        }
        require constraint {
            doc /* long workouts need to be supported */
            maxWorkoutDuration >= 6[h]
        }
    }
```

(`ch4.c.txt` ~446–458). A requirement may embed a concern usage *or* add a
`dependency` to the concern: "either … is adequate; it is not necessary to
use both." (`ch4.c.txt` ~470)

### Assume, require, and assert

"Assume constraints and require constraints are used within requirements …
Assert constraints may be used more generally to express invariant conditions
across the model." (`ch4.c.txt` ~521)

- **Assume:** "a condition that is presumed to be true for the requirement to
  be valid. It does not enforce the condition but assumes it as a given. …
  Assume constraints are only valid in a requirements definition or
  requirements usage."
- **Require:** "a condition that the system must satisfy for the requirement
  to be satisfied. Require constraints are only valid in a requirements
  definition or requirements usage."
- **Assert:** "a condition that must always be true. They declare an
  invariant condition. These are valid across all elements that can own
  constraints." (`ch4.c.txt` ~523–525)

Formal relation: "a requirement check has the form all assumptions true
implies all required constraints true. SysML v2 does not itself prescribe a
temporal evaluation order." (`ch4.c.txt` ~543)

Guard-then-test flow (`ch4.c.txt` ~547–549):

1. Evaluate every assume constraint.
2. If they all return true, evaluate each require constraint.
3. Report Pass only when every require constraint is true; otherwise Fail.

If an assumption is violated, "tools report that the requirement was not
evaluated rather than that it failed." (`ch4.c.txt` ~594)

Table 4.5 (semantic roles): require = postcondition/guarantee (failure =
design violates the requirement); assume = precondition/context (failure =
requirement is inapplicable); assert = invariant (failure = model, design, or
test violates an expected property). Responsibility: require → design;
assume → environment or stakeholder; assert → verification activity.

```sysml
requirement def MaxVehicleMass {
   subject ev : ElectricVehicle;
   attribute limit : MassValue = 2000 [kg];
   assume constraint {  // context the designer relies on
      ev.cargoMass <= 200 [kg] // payload limitation
   }
   require constraint {   // obligation on the design
      ev.totalMass <= limit
   }
   doc /* The vehicle shall not exceed the mass limit
          under the assumed maximum cargo load. */
}
```

(`ch4.c.txt` ~580–591)

Tips: put environment bounds in `assume`, design limits in `require`; keep
constraints atomic; parameterize for reuse. (`ch4.c.txt` ~596–599)

Treadmill example combining `doc`, subject, assume, and require:

```sysml
requirement 'Treadmill Speed Stability' {
        doc /* The treadmill shall vary speed of the belt by less than 1% with each foot strike by an running athlete.*/
        subject belt : Belt;
        attribute speedPreStrike : SpeedValue;
        attribute speedPostStrike : SpeedValue;
        attribute athleteMass : SpeedValue;
        assume constraint {
            speedPreStrike > 0 ['mi/h'] and speedPostStrike > 0 ['mi/h'] and athleteMass > 50 [lb]
            and athleteMass < 400 [lb]
        }
        require constraint {
            abs(speedPostStrike - speedPreStrike) < 0.01 * speedPreStrike
        }
    }
```

(`ch4.c.txt` ~527–540)

`satisfy` on the design element (shorthand `satisfy 'Treadmill Speed
Stability'` means "by self"):

```sysml
        satisfy requirement 'Set Treadmill Speed' by self;
        satisfy 'Req Pkg'::'Set Treadmill Speed'.'Stopping the Belt' by belt;
        satisfy 'Treadmill Speed Stability'; // shorthand for "by self"
```

(`ch4.c.txt` ~231–234)

### Traceability relations and their directions

Table 4.6 (`ch4.c.txt` ~607–631): feature membership (hierarchy),
parameterization (subject/actor/other parameters), dependency, derivation,
refinement, satisfy, verify.

**Feature membership:** nest requirements inside requirements (solid diamond
on the owner). "Set Treadmill Speed contains several other requirements."

**Dependency:** "any change in the supplier may impact the client." "Use a
dependency relation to relate use cases or capabilities to requirements. In
this case, the relation should go from the use case to the capability."
(`ch4.c.txt` ~ Dependency / When to use)

```sysml
    use case SafetyStop {
        subject treadmill : Treadmill;
        dependency  ucdep1 from SafetyStop to requirement10;
        dependency  usdep2 from SafetyStop to requirement11;
    }
```

(`ch4.c.txt` ~ package `UseCaseSafetyStopPkg`)

**Trace** is not a built-in relation. The book defines metadata and applies
it to a dependency (SysML v1 `«trace»` equivalent):

```sysml
    metadata def  <trace> Trace {
        doc /* trace is a user-redefined dependency */
        :>> annotatedElement : KerML::Root::Dependency;
    }
    #trace dependency  trace4 from useCase1 to requirement1;
```

(`ch4.c.txt` ~656–659, 703). Direction in the example: **from use case to
requirement**. "A `#trace` dependency is the generic 'there is a relationship
worth tracking' form."

**Derivation** is about *provenance* ("where did this come from?"), via the
`RequirementDerivation` library. Named ends, not `from`/`to`:

```sysml
    #derivation connection {
        end #original requirement ::> 'Source Req1';
        end #derive requirement ::> 'Derived Requirement';
    }
```

N-way: one `#original` and several `#derive` ends (`req1_derivation` in
`ch4.c.txt` ~710–718). `#original` is the source; `#derive` is the more
specific requirement produced from it.

**Refinement** "is metadata applied to a dependency, and is in … ModelingMetadata."
It is "about elaboration of meaning rather than origin."

Use-case / requirement example in chapter 5 (clear intent): refinement
**from the use case to the requirements** that elaborate it:

```sysml
    #refinement dependency from MaintainAircraftAttitude to
                                MaintainAttitude_Stability;
```

(`ch5.c.txt` ~209–218 area; Table 5.2: "refinement is often used from the
use case to the requirements.")

Chapter 4's requirement-to-requirement snippet goes the other way relative
to abstraction level:

```sysml
    #refinement dependency from 'Refined Req1' to 'Source Req2';
    #refinement dependency from 'Refined Req2' to 'Source Req2';
```

(`ch4.c.txt` ~833–834). Keep both quotes; do not invent a single direction
rule that "fixes" the book. For SE_assistant, the use-case pattern to
support is **from use case to requirement**.

**Satisfy:** declared on the design element, pointing at the requirement
("traceability from the design to the requirements"):

```sysml
    part 'Speed Demon' : Treadmill {
        satisfy requirement10 by 'Speed Demon';
        part 'Emergency Stop Button'{
            satisfy requirement11 by 'Emergency Stop Button';
        }
    }
```

(`ch4.c.txt` Satisfies example). Binding values while satisfying uses
redefinition (`:>>`) of the requirement's attributes (`ch4.c.txt` ~ part
`System` / `satisfy requirement6`).

**Verify:** declared *inside a verification case objective*, not as a
free-floating link:

```sysml
    verification testCase1 : TestCase {
        subject systemStates;
        objective testcaseObjective {
            verify requirement3;
        }
        return verdict : VerdictKind;
    }
```

(`ch4.c.txt` ~ `VerifiesExamplePkg`). "verify is not just a trace link on a
diagram: it is an explicit declaration inside a verification case that
establishes responsibility, traceability, and an expected outcome (verdict)."

### Requirements views

Graphical options: diagram (general view, good for relations), table, or
matrix ("At the time of writing, matrices are not supported in Cameo …
but I have no doubt they will be in the future."). (`ch4.c.txt` Requirements
views)

Table view: one requirement per row; must `expose`, may `filter`. Nested
requirements need deep inclusion `**`:

```sysml
    view 'Req Table' : 'SysML Standard Diagrams'::rt {
        expose 'Req Pkg'::**; // deep inclusion
        filter hastype SysML::RequirementUsage;
    }
```

(`ch4.c.txt` ~916–925). "Tables are the best view for reviewing many
requirements and their properties, including documentation, parameters,
attributes, and constraints."

---

## Chapter 5 — Use cases (and cases)

A *case* is "a CalculationDefinition for a process … relative to a subject,
possibly involving … actors, producing a result that meets an objective."
All cases have: subject, objective (a RequirementUsage), optional actors,
result, and subcases. (`ch5.c.txt` ~19–27)

| | Use case | Analysis case | Verification case |
|---|---|---|---|
| Goal | Deliver a result to actor(s) | Evaluate subject's properties | Check requirement satisfaction |
| Result | Value provided to actor | Metric / analysis outcome | Verdict (pass/fail/etc.) |
| Actors | Required | Optional | Optional |
| Keyword | `use case` | `analysis` | `verification` |

(Table 5.1, `ch5.c.txt` ~56–79)

"It is imperative that the use case returns an observable result to at least
one actor; if a use case is completely invisible to all actors … it cannot
be considered a use case." It need not be initiated by an actor (autonomous
systems). (`ch5.c.txt` ~ Defining use cases)

Use cases "model system capabilities." "Each of these steps should trace to
one or more requirements. If steps are missing, then requirements are
missing." The "key outcome of use case analysis is better requirements."
(`ch5.c.txt` ~ The value of use cases; Summary)

### Best practices

- **Coherence:** a use case's requirements should share subject/topic; do
  not mix unrelated capabilities.
- **Coverage:** "it is most profitable to represent use cases as being
  refined by a set of requirements; that is, there will be a refinement
  relation from the use case to each related requirement (although a simple
  dependency relation can be used if desired)." All functional and QoS
  requirements should appear in at least one use-case step or property, and
  vice versa. Static properties (mass, volume) often do not belong on use
  cases. (`ch5.c.txt` ~ Covering all the functional and QoS requirements)
- **Independence:** "different use cases do not depend on the same
  requirements and the use cases divide the requirements into (largely)
  disjoint sets." Design reuse across use cases is fine; requirement overlap
  is not. (`ch5.c.txt` ~ Being independent)
- **Size:** "For practicality, use cases should depend on anywhere from 10
  to 100 requirements. … Most commonly, a use case has two or three dozen
  requirements. … You should never have a use case that only depends on one
  or two requirements." (`ch5.c.txt` ~ Managing use case size). Anti-patterns
  later say "Each use case should be refined by at least a dozen
  requirements."
- **Actors:** at least one; may be humans or external systems/items; must be
  outside the subject.
- **Names:** verb or verb-phrase (`Maintain Attitude`), never a noun phrase
  (`Flight Management System`).
- **Documentation:** `doc`, often on the objective.
- **Objective:** required in practice. "An objective is actually a kind of
  requirement … it can own assume constraints (modeling pre-conditions) and
  require constraints (modeling post-conditions) for the use case, whereas
  the use case itself cannot own these kinds of constraints directly."
  (`ch5.c.txt` ~ Objective)

### Constraints on a use case

| Role | Where | Keyword |
|---|---|---|
| Preconditions | Inside the **objective** | `assume constraint` |
| Postconditions | Inside the **objective** | `require constraint` |
| Invariants | In the **use case body**, not the objective | `assert constraint` |

"The relationship between assume and require constraints is logical rather
than temporal. … SysML v2 does not specify that assume constraints are
evaluated before the use case executes or that require constraints are
evaluated after it completes." (`ch5.c.txt` ~ Constraints)

```sysml
use case MaintainAircraftAttitude {
    subject vehicle : Aircraft;
    actor driver : Pilot;
    actor wind : 'Wind Condition';
    objective maintainAttitudeObjective {
        doc /* maintain aircraft stability to support flight operations */
        subject vehicle : Aircraft;
        assume constraint inAir : Precondition {
            doc /* Aircraft is in flight */
        }
        require constraint stableAttitude : Postcondition {
            doc /* Aircraft stability is maintained */
        }
    }
    assert constraint sensorAvailability : Invariant {
        doc /* rotational sensors for roll, pitch, and yaw are continuously available */
    }
    #refinement dependency from MaintainAircraftAttitude to
                                MaintainAttitude_Stability;
}
```

(`ch5.c.txt` ~ MaintainAircraftAttitude example)

Parameters crossing the boundary (`in item`, `in attribute`) plus assume/
require in the objective: see `UCParametersExample` / `maintainAirSpeed`
(`ch5.c.txt` ~432–465; also `repo/ch5/UCParametersExample.sysml`).

### Use case def vs usage

"Employ a use case definition when you want to define a kind or type of use
case and a use case usage when you want to create a use case." Definitions
are templates (e.g. `'Safety Use Case'` with `hazard` and
`safetyIntegrityLevel`); operational scenarios should be usages.
(`ch5.c.txt` ~ Use case usages versus use case definitions)

```sysml
use case def <MedUC> MedicalUseCase; // use case definition
use case ventilateUC: MedicalUseCase; // use case usage
```

This is an important difference from SE_assistant's current preference for
`use case def` as the everyday form. The book's anti-pattern is explicitly
`use case def Control Aircraft Attitude` when you meant a usage.

### Include vs composition

`include` is unconditional reuse of another use case ("always performed").
It is referential; the included use case stays independently defined.

```sysml
    use case executeFlightMission {
        subject aircraft : Aircraft;
        actor pilot : Pilot;
        include preFlightCheck {
            objective  {}
        }
        include maintainAirSpeed;
        objective  {
            doc /* Complete the flight mission from take-off to landing. */
        }
    }
```

(`ch5.c.txt` ~ Include example; `repo/ch5/IncludeExamplePkg.sysml`)

Composition: a nested `use case` inside another *without* `ref` (and without
`include`) is owned by the parent. "If the containing use case's performance
ends, all composite sub-use case performances end with it." Shared,
standalone behavior → `include`. Integral sub-task that only exists inside
the parent → composition (`ch5.c.txt` ~ Use case inclusion or composition?).

`include` can also specialize: `include use case auth :> authenticate;` and
then sequence included cases with `first` / `decide` (`UCInclusionExample`,
`ch5.c.txt` ~ package after Figure 5.8).

### Behavioral refinement

Specify *how* the capability unfolds with actions (`first` / `then`,
`decide`, `merge`) or with a state machine, or both. Actions owned by the
use case: `repo/ch5/UCWithActionsPkg.sysml`. Use case with an exhibited /
owned state machine: `repo/ch5/InfusionPumpExample.sysml`.

### Anti-patterns (`ch5.c.txt` ~1300–1332)

| Anti-pattern | Best practice |
|---|---|
| Noun-phrase names (`System Controller`, `Aircraft Attitude`) | Verb phrases (`Adjust Aircraft Attitude`, `Manage System Power`) |
| `use case def Control Aircraft Attitude` for an operational scenario | `use case Control Aircraft Attitude` (a usage) |
| No subject or actors (`Perform Behavior`) | Declare subject and at least one external actor |
| Internal parts as actors (`Internal Sensor`) | Actors are outside the subject (`Operator`, `Diagnostic Tool`) |
| Sequencing use cases (`Turn On → Turn Off`) | Model flow with actions or states; exception: coordinating *included* use cases |
| Vague names (`Perform Behavior`) | Goal-oriented (`Log Flight Data`, `Initiate Self-Test`) |
| Overly small use cases (`Turn On`, `Turn Off`) | Consolidate (`Manage Power Mode`); "refined by at least a dozen requirements" |
| Verb-phrase part names (`Perform Maintenance` as a part) | Noun phrases (`Maintenance Technician`) |

### Use case relations (Table 5.2)

Feature membership, parameterization (`subject` / `actor` / other),
dependency ("Often used from the use case to the requirements"),
refinement ("Indicates that the target refines or elaborates the source.
… often used from the use case to the requirements"), specialization
(`:>`), and inclusion.

---

## Pointers

- Cleaned text: `book-text/ch3.c.txt`, `ch4.c.txt`, `ch5.c.txt`
- Matching examples: `examples/ch4/`, `examples/ch5/`, and `repo/ch3`–`ch5`
- Tool ideas drawn from these chapters: `notes/ideas-for-se-assistant.md`
