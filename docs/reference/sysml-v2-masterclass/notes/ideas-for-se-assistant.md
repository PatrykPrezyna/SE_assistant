# Ideas for SE_assistant from the SysML v2 Masterclass

Concrete patterns worth considering for the tool. Repo items point at
`/workspace/sysml-v2-masterclass/repo/` (unchanged copies of
the most useful ones are also under `/workspace/sysml-v2-masterclass/examples/`).
These are suggestions, not a commitment to implement them.

The book’s diagrams are drawn in CATIA Magic / Cameo 2026x. Many example
files end with `view '…' : DS_Views::SymbolicViews::gv;`, which is a Cameo
view, not a portable SysML `viewpoint def`. Prefer the standard
`view def` + `expose` / `filter` / `render` examples if the tool ever
emits textual views.

## New or stronger diagram types

1. **State machine view.** Explorer currently skips `state`. The book’s
   basic syntax is compact and teachable: `state def`, entry / do / exit,
   and `transition … accept … if … do … then`.
   Source: `ch12/BasicSyntax.sysml`, also `ch12/ThermostatModel.sysml`,
   `ch12/ConcurrentStates.sysml`. A use case can also own a state machine:
   `ch5/InfusionPumpExample.sysml`.

2. **Sequence / interaction view.** `send` / `accept` and `message` are
   used for interactions between parts (and in some use cases). This is a
   natural next diagram after activity swimlanes, especially during
   interviews that talk about “who tells whom.”
   Source: `ch11/SendAcceptExample.sysml`,
   `ch11/MessagingInteractionExampleFromTextGuide.sysml`,
   `ch11/FlowVsMessageEndPoints.sysml`, `ch5/UCWithMessages.sysml`.

3. **Allocation view.** `allocate <action> to <part>` and typed
   `allocation def` with behavior/host ends. Useful once a use-case
   activity exists and the user starts assigning steps to system parts.
   Source: `ch8/AllocationExampleSimple.sysml`, `ch9/AllocationExample.sysml`.

4. **Ports and interfaces on the structure/context view.** Conjugated
   ports (`~PortDef`), `connect`, and `interface def` with `end` / `bind` /
   `flow`. Decomposed (composite) ports are the richer pattern.
   Source: `ch8/ConjugatedBidirectionalPorts.sysml`,
   `ch8/InterfaceExample.sysml`, `ch9/DecomposedInterfaceExample.sysml`.

5. **Analysis / calculation view.** `calc def` plus `analysis def` with a
   subject, a returned value, and a `require constraint` in the objective.
   The cooling example is especially close to the spine-cooling work.
   Trade studies (solar array) are a later step.
   Source: `ch14/CoolingAnalysisExample.sysml`, `ch13/SimpleCalcs.sysml`,
   `ch14/SolarArrayTradeStudyExample.sysml`.

6. **Standard textual views (optional).** A reusable `view def` that
   `filter`s element kinds and `render`s as a tree or table, then a `view`
   that `expose`s a package. Different from Cameo `DS_Views`. Could later
   back the explorer’s view dropdown with model-level view definitions.
   Source: `ch3/MyCustomViews.sysml`, `ch2/SampleRequirements.sysml`.

## Example models the tool could offer

7. **Infusion pump use case.** A simple medical-device example already in
   the book: pump + patient + clinician, pre/post constraints, and a
   low-power rainy-day state machine. Good companion (or alternative) to
   the insulin-pump example button.
   Source: `ch5/InfusionPumpExample.sysml`.

8. **Use case with a live activity.** Actions owned by the use case,
   `first` / `then`, `decide` / `merge`, `start` / `done`, and
   `succession flow` of values. This is the closest book match to the
   current activity-diagram work.
   Source: `ch5/UCWithActionsPkg.sysml` (medical vaporizer).

9. **Ventilator concern + requirement + use case.** Shows `stakeholder`
   and `actor` on a `concern def`, a computable `require constraint` on a
   requirement, and a use case with input parameters.
   Source: `ch6/ReqConcernUCExamplePkg.sysml`.

10. **Swimlane mapping via `perform` on parts.** The book’s swimlanes are
    not `perform … by` and not `perform` inside an `actor`. A part
    `perform`s a package-level action, and nested parts `perform`
    `parentAction.step`. If the explorer’s actor-swimlane convention stays
    as it is, the chat/docs should still recognize this part-based form
    when a user pastes book-style text.
    Source: `ch11/FlightControlSwimlanesExample.sysml`,
    `ch11/SwimlaneExample.sysml`.

## Validation and language rules

11. **Accept both explicit and implicit fork/join.** The book shows named
    `fork` / `join` nodes *and* the same concurrency written as several
    `first A then B` successions with no node. A validator should not
    require a named fork if multiple successions leave the same predecessor
    (or join on the same successor).
    Source: `ch11/ControlNodes.sysml` packages `ForkExampleWithNode`,
    `ForkExampleWithoutNode`, `JoinExampleWithNode`,
    `JoinExampleWithoutNode`.

12. **Two legal decide styles.** Guarded successions
    (`first routeGate if cond then action`) and `if` / `else` attached to
    a `decide` node, plus a shorthand `if cond then action` with no decide
    node. The activity editor should round-trip at least the first two.
    Source: `ch11/ControlNodes.sysml`, `ch11/IfActionExample2.sysml`,
    `ch5/UCWithActionsPkg.sysml`.

13. **Item flow syntaxes.** Structure-level
    `flow name : Item from a.out to b.in` and action-level
    `succession flow a.payload to b.payload` (and `flow source.fluid to
    sink.fluid` inside an `interface def`). The phrase “item flow” is a
    comment, not a keyword.
    Source: `ch6/ItemFlowPkg.sysml`, `ch11/BasicAction.sysml`,
    `ch8/InterfaceExample.sysml`.

14. **Traceability relations to parse (and maybe draw).** The book’s
    derivation form is `#derivation connection { end #original …; end
    #derive …; }` after `private import RequirementDerivation::*;`. It
    also uses `#trace dependency` and `#refinement dependency`. SE_assistant
    currently prefers `#derivation dependency`, which does not appear in
    this repo. Worth accepting the library `connection` form so models
    copied from the book still trace.
    Source: `ch4/DerivePkg.sysml`, `ch4/ReqRelationsPkg.sysml`.

15. **Computable requirements.** `require constraint` / `assume constraint`
    on a requirement or concern, `satisfy <req> by <part>`, and
    `verification` cases whose `objective` has `verify <req>` and a
    `VerdictKind` return. A later “check this requirement” feature could
    use the ch14 pattern.
    Source: `ch3/MyCustomViews.sysml`, `ch4/SatisfiesPkg.sysml`,
    `ch4/VerifiesExamplePkg.sysml`, `ch14/RequirementsPkg_2.sysml`.

16. **Use case `include`.** Simple and worth supporting in the use-case
    view (and in chat: “this use case includes pre-flight check”).
    Source: `ch5/IncludeExamplePkg.sysml`.

17. **Concerns as first-class elements.** `concern def` with `subject`,
    `stakeholder`, optional `actor`, and constraints. Distinct from a
    requirement; good for interview notes that are not yet shall-statements.
    Source: `ch4/Req Pkg.sysml`, `ch6/ReqConcernUCExamplePkg.sysml`.

18. **Metadata tags on requirements.** `metadata def` plus `@RequirementInfo
    { status = …; author = …; }`. A lightweight way to show requirement
    status without a separate process file.
    Source: `ch3/MetadaDataExamplePkg.sysml`.

## What not to copy blindly

19. **Cameo-only view lines.** Do not emit `DS_Views::SymbolicViews::gv`
    from the explorer or the chat. Keep views either as SE_assistant View
    documents or as standard `view def` / `view` text.

20. **Quoted names with spaces.** Legal SysML, and common in the book
    (`'Microwave Oven'`), but they fight the tool’s UpperCamelCase /
    lowerCamelCase convention. Chat should prefer unquoted CamelCase when
    it writes new elements.

21. **`variation` / `variant` keywords.** Not used. “Variants” in the book
    are ordinary specializations (`part def HybridVehicle :> Vehicle`).
    Source: `ch8/VehicleRequirements.sysml`.

22. **Timeslices, snapshots, and individuals.** Present in ch10 and some
    ch8 “as-built” examples (`ch10/TemporalSlicesAndShots.sysml`,
    `ch8/AsBuiltFuelSystem.sysml`). Powerful, but advanced; leave until
    the core views are solid.

23. **`illegalStuff.sysml`.** Treat as a cautionary example from ch6, not
    a template. The file itself has almost no commentary on what is illegal.

Book-chapter notes (private O'Reilly extract) are in `notes/book-ch01-02.md`,
`book-ch03-05.md`, `book-ch06-10.md`, and `book-ch11-14.md`.

## From the book chapters

These ideas come from the prose of chapters 1–14, not only the companion
`.sysml` files. Line references are to `book-text/chN.c.txt`.

24. **Requirement quality checks in chat / lint (ch4).** Flag requirement
    `doc` text that uses `should`/`will`/`may` when a normative `shall` was
    expected; missing units or ranges; conjunctions (`and`/`or`) that likely
    merge two needs; negatives ("shall not"); escape clauses ("except when");
    absolutes ("24/7"); and vague timing ("as soon as possible",
    "eventually"). Offer an EARS rewrite:
    `While <precondition>, when <trigger>, the <system> shall <behavior> with <QoS>`.
    Source: `book-ch03-05.md` (EARS and Table 4.3).

25. **Requirements table view (ch4).** A table, one requirement per row,
    showing short name, `doc`, subject, constraints, and relations, is "the
    best view for reviewing many requirements." Nested requirements need
    deep inclusion (`expose Pkg::**` plus `filter hastype
    SysML::RequirementUsage`). Source: `ch4.c.txt` Requirements views;
    example syntax in `book-ch03-05.md`.

26. **Assume / require / assert in requirements and use-case objectives
    (ch4–5).** Chat and the editor should put preconditions in the use-case
    **objective** as `assume constraint`, postconditions as `require
    constraint`, and invariants in the use-case body as `assert constraint`.
    The use case itself cannot own assume/require. Evaluation is logical
    (`assumes imply requires`), not a defined temporal order; a violated
    assume means "not evaluated," not "fail." Source: `ch5.c.txt` Constraints
    / `MaintainAircraftAttitude`; `ch4.c.txt` Table 4.5.

27. **Trace from use case to requirements with `#refinement dependency`
    (ch5).** "There will be a refinement relation from the use case to each
    related requirement (although a simple dependency relation can be used)."
    Support `#refinement dependency from <useCase> to <requirement>` and
    library `#derivation connection` with `#original` / `#derive` ends.
    Source: `ch5.c.txt` best practices and Table 5.2; `ch4/DerivePkg.sysml`.

28. **Use-case size and naming lint (ch5).** Warn if a use case traces to
    fewer than about 10 requirements (book: 10–100, typically two or three
    dozen; "never … one or two"; anti-pattern also says "at least a dozen").
    Prefer verb-phrase names; reject noun-phrase use-case names and
    verb-phrase part names; require a subject and at least one external
    actor; do not allow internal parts as actors; do not sequence use cases
    with control-flow arrows (except coordinating `include`s). Source:
    `ch5.c.txt` best practices and anti-patterns.

29. **Prefer use-case *usages* for operational scenarios (ch5).** The book
    treats `use case def` as a *type/template* (e.g. a Safety Use Case with
    SIL). Everyday scenarios should be `use case Name { … }` usages. This
    differs from SE_assistant's current preference for `use case def`. Worth
    a product decision, and at least accepting both. Source: `ch5.c.txt`
    "Misusing use case definitions instead of usages."

30. **`include` of use cases (ch5).** Unconditional reuse of a shared
    scenario (`include preFlightCheck`). Distinct from nested composition
    (owned sub-use cases). Chat: "this use case includes pre-flight check."
    Source: `ch5/IncludeExamplePkg.sysml`.

31. **Concerns with stakeholders (ch4, ch6).** `concern def` with
    `stakeholder` (and optional `actor`), `assume`/`require`. A requirement
    may embed a concern usage *or* depend on the concern, not necessarily
    both. Good for interview notes that are not yet shall-statements.
    Source: `ch4.c.txt` Concerns; `ch6/ReqConcernUCExamplePkg.sysml`.

32. **Swimlanes are diagrammatic `perform` on parts (ch11).** Do not invent
    a `perform … by` or a swimlane model element. Draw lanes from
    `perform mainControl.acquireIMU` on nested parts; the orchestrating
    `action` stays at package (or use-case) level. "Swimlanes do not have
    standalone semantics." Also accept the tool's actor-body `perform`
    convention, but parse the book form when users paste it. Source:
    `ch11.c.txt` Swimlanes; `ch11/FlightControlSwimlanesExample.sysml`.

33. **Fork/join optional; merge is not (ch11).** Multiple successions from
    one predecessor *are* a fork; multiple successions into one successor
    *are* a join (synchronize). A named `fork`/`join` only clarifies intent.
    A **merge** *does* change semantics: the next step starts when *any*
    incoming path completes, and is the usual way to loop. A validator must
    not treat "several arrows into one action" as a merge. Overlapping
    decide guards are a model defect (nondeterministic); no true guard and
    no `else` leaves the token stuck. Source: `ch11.c.txt` Control nodes;
    `ch11/ControlNodes.sysml`.

34. **`succession flow` vs `flow` vs `first … then` (ch11).** Order only,
    data only, or both. The activity editor should round-trip
    `succession flow a.payload to b.payload` and
    `flow name : Item from a to b`. Source: `ch11.c.txt` Succession flow
    semantics; `ch11/BasicAction.sysml`, `ch6/ItemFlowPkg.sysml`.

35. **State-machine view details (ch12).** No initial pseudostate: use
    `then FirstState;` after entry, or `first start then FirstState;`.
    Transition form: `transition t first S accept ev if guard do effect then T;`.
    Support `accept after 5 [s]`, `exhibit flightModes : FlightModes { … }`
    (reusable submachine; does not inherit the exhibitor's clock), and
    parallel AND states. Source: `ch12.c.txt` Basic syntax, Exhibit states;
    `ch12/BasicSyntax.sysml`, `ch12/DroneExhibitExample.sysml`.

36. **Analysis and verification cases (ch14).** An `analysis def` whose
    objective `require constraint`s the *result* of a `calc` (see
    `CoolingAnalysisExample` — close to spine-cooling). Verification cases
    return `VerdictKind`, use `PassIf(...)`, put `verify <req>` in the
    objective, and nest/aggregate subordinate cases. Trade studies
    (`analysis : TradeStudy`) compare alternatives with weights and a
    Maximize/Minimize objective — a later feature. Source:
    `ch14/CoolingAnalysisExample.sysml`, `ch14/RequirementsPkg_2.sysml`,
    `ch14/SolarArrayTradeStudyExampleWithUtility.sysml`.

37. **Package layout by model size (ch6).** Default new SE_assistant
    projects as *toy* or *small*: a single package or a few peer packages,
    or packages that mirror architecture / use cases. Do **not** split
    primarily by "pillar" (requirements vs structure vs behavior) — the
    book says that scatters tightly coupled elements. Behavior should stay
    near the parts that perform it. Federated "huge" organization is for
    20+ engineers, not this tool's current scope. Source: `ch6.c.txt`
    Toy / Small / Large / Huge model organization.

38. **One view, one mission (ch1–2).** Every explorer view should have an
    explicit purpose (the author puts a "mission" comment on the diagram).
    Do not overload a single view with context, interfaces, and a taxonomy.
    The `.sysml` text is ground truth; graphics are a subset (ch2/ch3).
    Source: `ch1.c.txt` Right focus / Right views; `ch2.c.txt` model
    element vs symbol.

39. **Hypothesis-driven chat (ch1).** The Eightfold "Right effort" practice
    is: form a testable hypothesis, implement a small change, verify, then
    elaborate (nanocycles). The chat already asks for details before adding
    a nurse; generalize that to "propose, confirm, write, show the view."
    Source: `ch1.c.txt` Right effort / hypothesis-driven modeling.

40. **Never emit Cameo `DS_Views` (ch3).** If the tool writes a textual
    `view`, use `StandardViewDefinitions` / `SysML Standard Diagrams` and
    `expose` / `filter` / `render`. `DS_Views::SymbolicViews::gv` is
    Cameo-specific. Source: `ch3.c.txt` Standard views and tool-specific
    implementations.
