# Curated SysML v2 examples

Unchanged copies of selected `.sysml` files from the companion repository of
*SysML v2 Masterclass* by Bruce Powel Douglass (Packt, ISBN 9781805127192).

- Source: https://github.com/BruceDouglass/SysML-v2-MasterClass
- Snapshot: commit `b1c28eea2a897daf1caac4655870524817b5cc12` (2026-10-30)
- License: Apache License 2.0 (see `LICENSE` in this folder)
- These files were copied as-is. Chapter folder names are kept so each file
  can be traced back to the book.

The full clone, including every chapter file and `appendix.pdf`, is at
`/workspace/sysml-v2-masterclass/repo/`.

## Why these files

| File | Why it is useful for SE_assistant |
|---|---|
| `ch5/InfusionPumpExample.sysml` | Medical-device use case (close to the insulin-pump example), with actors, objective constraints, and an exhibited state machine. |
| `ch5/UCWithActionsPkg.sysml` | Actions owned by a use case, with `first`/`then`, `decide`/`merge`, `start`/`done`, and `succession flow`. |
| `ch5/IncludeExamplePkg.sysml` | `include` between use cases. |
| `ch5/Authenticator Pkg.sysml` | `use case def` plus specialization (`:>`) of a use case and of a nested `action def`. |
| `ch11/SwimlaneExample.sysml` | Swimlanes via `perform` on **parts**, not `perform … by`. |
| `ch11/FlightControlSwimlanesExample.sysml` | Same pattern on a slightly richer controller example. |
| `ch11/ControlNodes.sysml` | `decide`, `fork`, `join`, `merge`, plus implicit fork/join without named nodes. |
| `ch11/BasicAction.sysml` | `action def`, `first start then`, and `succession flow` of items. |
| `ch4/DerivePkg.sysml` | Library-style `#derivation connection` with `#original` / `#derive` ends. |
| `ch4/ReqRelationsPkg.sysml` | `#trace dependency`, `#refinement dependency`, binary and n-way `#derivation connection`, and `satisfy`. |
| `ch4/SatisfiesPkg.sysml` | `satisfy <req> by <part>`. |
| `ch4/VerifiesExamplePkg.sysml` | `verification` cases whose `objective` uses `verify`. |
| `ch6/ReqConcernUCExamplePkg.sysml` | `stakeholder` and `actor` on a `concern def`, plus a computable requirement. Medical (ventilator). |
| `ch6/ItemFlowPkg.sysml` | `flow <name> : Item from a to b`. |
| `ch8/ConjugatedBidirectionalPorts.sysml` | `port def`, conjugation (`~`), and `connect`. |
| `ch8/AllocationExampleSimple.sysml` | `allocation def` and `allocate <action> to <part>`. |
| `ch3/MyCustomViews.sysml` | Standard `view def` with `filter`, `render`, and `expose` (not the Cameo `DS_Views` shorthand). |
| `ch12/BasicSyntax.sysml` | `state def`, entry/do/exit, and `transition … accept … if … do … then`. |
| `ch13/SimpleCalcs.sysml` | `calc def` and calling a calc from an action. |
| `ch14/CoolingAnalysisExample.sysml` | `analysis def` with subject, `calc`, and a `require constraint` in the objective. |

Cameo-specific lines such as `view '…' : DS_Views::SymbolicViews::gv;` appear in several of these files. They are tool views for CATIA 2026x, not portable SysML viewpoint definitions.
