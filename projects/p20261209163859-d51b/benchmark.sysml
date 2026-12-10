// Generated from process/benchmark.yaml by competitive_benchmarking.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
package CompetitiveBenchmarking {
    abstract part def CompetingProduct {
        doc /* A product the team competes with, or that a customer would use instead. Each attribute satisfies<Need> rates how well it satisfies that stakeholder need as the customers perceive it, from 1 (not satisfied) to 5 (fully satisfied). */
    }

    part def TraditionalManualCleaning :> CompetingProduct {
        doc /* Broom, mop, and dustpan cleaning by hand. What we take from it: Time-consuming and labor-intensive; the new system should automate this. */
        attribute satisfiesQuickCleanup : Integer = 1;
        attribute satisfiesReducedWorkload : Integer = 1;
        attribute satisfiesSafetyAndCompliance : Integer = 1;
        attribute satisfiesBudgetEfficiency : Integer = 1;
        attribute satisfiesTeacherSatisfaction : Integer = 2;
        attribute satisfiesIntuitiveMaintenance : Integer = 2;
        attribute satisfiesRepairInstructions : Integer = 1;
        attribute satisfiesDiagnosticSupport : Integer = 1;
        attribute satisfiesRemoteSupport : Integer = 1;
        attribute satisfiesProductManagerSupport : Integer = 1;
        attribute satisfiesMechanicalEngineerSupport : Integer = 1;
        attribute satisfiesSoftwareEngineerSupport : Integer = 1;
    }

    part def CommercialVacuumCleaner :> CompetingProduct {
        doc /* Standard industrial upright or canister vacuum cleaner. What we take from it: Effective at cleaning but requires manual operation and maintenance; the new system should add automation and safety detection. */
        attribute satisfiesQuickCleanup : Integer = 3;
        attribute satisfiesReducedWorkload : Integer = 3;
        attribute satisfiesSafetyAndCompliance : Integer = 2;
        attribute satisfiesBudgetEfficiency : Integer = 1;
        attribute satisfiesTeacherSatisfaction : Integer = 1;
        attribute satisfiesIntuitiveMaintenance : Integer = 2;
        attribute satisfiesRepairInstructions : Integer = 2;
        attribute satisfiesDiagnosticSupport : Integer = 2;
        attribute satisfiesRemoteSupport : Integer = 2;
        attribute satisfiesProductManagerSupport : Integer = 1;
        attribute satisfiesMechanicalEngineerSupport : Integer = 1;
        attribute satisfiesSoftwareEngineerSupport : Integer = 1;
    }
}
