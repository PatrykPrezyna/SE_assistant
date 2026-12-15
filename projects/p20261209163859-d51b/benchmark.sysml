// The products the team compares the system with. The activity Benchmark
// competitive products reads and changes this file in place. Edits by hand
// are kept.
package CompetitiveBenchmarking {
    private import ScalarValues::*;

    abstract part def CompetingProduct {
        doc /* A product the team competes with, or that a customer would use instead. Each attribute satisfies<Need> rates how well it satisfies that stakeholder need as the customers perceive it, from 1 (not satisfied) to 5 (fully satisfied). */
        attribute lesson : String;
    }

    part def TraditionalManualCleaning :> CompetingProduct {
        doc /* Broom, mop, and dustpan cleaning by hand. */
        attribute :>> lesson = "Labor-intensive baseline; the new system must reduce staff workload significantly.";
        attribute satisfiesReducedWorkload : Integer = 1;
        attribute satisfiesQuickCleanup : Integer = 1;
        attribute satisfiesChildSafety : Integer = 1;
        attribute satisfiesComplianceDocumentation : Integer = 1;
        attribute satisfiesCostEffectiveness : Integer = 1;
        attribute satisfiesMaintenanceCostReduction : Integer = 1;
        attribute satisfiesTeacherSatisfaction : Integer = 2;
        attribute satisfiesIntuitiveMaintenance : Integer = 2;
        attribute satisfiesRepairInstructions : Integer = 1;
        attribute satisfiesFaultIdentification : Integer = 1;
        attribute satisfiesRemoteDiagnostics : Integer = 1;
        attribute satisfiesRemoteGuidance : Integer = 1;
        attribute satisfiesRemoteMonitoring : Integer = 1;
    }

    part def CommercialVacuumCleaner :> CompetingProduct {
        doc /* Standard industrial upright or canister vacuum cleaner. */
        attribute :>> lesson = "Requires manual operation; the new system adds autonomous scheduling and toy detection.";
        attribute satisfiesReducedWorkload : Integer = 3;
        attribute satisfiesQuickCleanup : Integer = 3;
        attribute satisfiesChildSafety : Integer = 2;
        attribute satisfiesComplianceDocumentation : Integer = 2;
        attribute satisfiesCostEffectiveness : Integer = 1;
        attribute satisfiesMaintenanceCostReduction : Integer = 1;
        attribute satisfiesTeacherSatisfaction : Integer = 1;
        attribute satisfiesIntuitiveMaintenance : Integer = 2;
        attribute satisfiesRepairInstructions : Integer = 2;
        attribute satisfiesFaultIdentification : Integer = 2;
        attribute satisfiesRemoteDiagnostics : Integer = 2;
        attribute satisfiesRemoteGuidance : Integer = 2;
        attribute satisfiesRemoteMonitoring : Integer = 2;
    }

    part def ConsumerRobotVacuum :> CompetingProduct {
        doc /* Household robot vacuum with camera-based obstacle avoidance and a self-emptying dock. */
        attribute :>> lesson = "Autonomous navigation and docking are mature and cheap; it avoids toys instead of putting them away and has no remote service access, which is where the new system adds value.";
    }

    part def CommercialCleaningRobot :> CompetingProduct {
        doc /* Autonomous floor scrubber for offices and airports with fleet monitoring. */
        attribute :>> lesson = "Remote monitoring and service of a cleaning robot are proven in practice; it is too large, loud, and expensive for a day care classroom.";
    }
}
