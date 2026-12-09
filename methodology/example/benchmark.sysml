// Generated from process/benchmark.yaml by competitive_benchmarking.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
package CompetitiveBenchmarking {
    abstract part def CompetingProduct {
        doc /* A product the team competes with, or that a customer would use instead. Each attribute satisfies<Need> rates how well it satisfies that stakeholder need as the customers perceive it, from 1 (not satisfied) to 5 (fully satisfied). */
    }

    part def GravityDripWithWarmer :> CompetingProduct {
        doc /* A gravity drip set with a separate inline fluid warmer. What we take from it: Cheap and familiar to the nurses, but the flow cannot be stopped at once. A stop the nurse can reach without a tool sets the pump apart. */
        attribute satisfiesSetTargetTemperature : Integer = 2;
        attribute satisfiesStableTemperature : Integer = 2;
        attribute satisfiesStopWithoutDelay : Integer = 2;
        attribute satisfiesSafeTissueTemperature : Integer = 3;
        attribute satisfiesTraceableNeeds : Integer = 1;
        attribute satisfiesShownConformity : Integer = 2;
        attribute satisfiesReachWearParts : Integer = 5;
    }

    part def StandardInfusionPump :> CompetingProduct {
        doc /* A volumetric infusion pump that delivers fluid warmed beforehand in a cabinet. What we take from it: Its stop and flow control are the standard to match. It has no temperature control, which the pump adds. */
        attribute satisfiesSetTargetTemperature : Integer = 1;
        attribute satisfiesStableTemperature : Integer = 2;
        attribute satisfiesStopWithoutDelay : Integer = 5;
        attribute satisfiesSafeTissueTemperature : Integer = 3;
        attribute satisfiesTraceableNeeds : Integer = 3;
        attribute satisfiesShownConformity : Integer = 4;
        attribute satisfiesReachWearParts : Integer = 4;
    }
}
