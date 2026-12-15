// Generated from process/benchmark.yaml by competitive_benchmarking.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
package CompetitiveBenchmarking {
    private import ScalarValues::*;

    abstract part def CompetingProduct {
        doc /* A product the team competes with, or that a customer would use instead. Each attribute satisfies<Need> rates how well it satisfies that stakeholder need as the customers perceive it, from 1 (not satisfied) to 5 (fully satisfied). */
    }

    part def TraditionalManualCleaning :> CompetingProduct {
        doc /* Broom, mop, and dustpan cleaning by hand. What we take from it: Time-consuming and labor-intensive; the new system should automate this. */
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
        doc /* Standard industrial upright or canister vacuum cleaner. What we take from it: Effective at cleaning but requires manual operation and maintenance; the new system should add automation and safety detection. */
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
}
