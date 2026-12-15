// The products the team compares the system with. The activity Benchmark
// competitive products reads and changes this file in place. Edits by hand
// are kept.
package CompetitiveBenchmarking {
    private import ScalarValues::*;

    abstract part def CompetingProduct {
        doc /* A product the team competes with, or that a customer would use instead. */
        attribute lesson : String;
    }

    part def GravityDripWithWarmer :> CompetingProduct {
        doc /* A gravity drip set with a separate inline fluid warmer. */
        attribute :>> lesson = "Cheap and familiar to the nurses, but the flow cannot be stopped at once. A stop the nurse can reach without a tool sets the pump apart.";
    }

    part def StandardInfusionPump :> CompetingProduct {
        doc /* A volumetric infusion pump that delivers fluid warmed beforehand in a cabinet. */
        attribute :>> lesson = "Its stop and flow control are the standard to match. It has no temperature control, which the pump adds.";
    }
}
