// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
    }

    requirement <'NEED-1'> QuickCleanup : StakeholderNeed {
        doc /* The system shall enable quick classroom cleanup so the teacher can spend more time with children rather than on cleaning tasks. */
        stakeholder teacher : Teacher;
    }

    requirement <'NEED-2'> ReducedWorkload : StakeholderNeed {
        doc /* The system shall help reduce the workload of cleaning personnel by efficiently cleaning the space. */
        stakeholder cleaningPersonnel : CleaningPersonnel;
    }

    requirement <'NEED-7'> SafetyAndCompliance : StakeholderNeed {
        doc /* The system shall detect safety hazards and defects to prevent injuries and litigation from parents. */
        stakeholder director : Director;
    }

    requirement <'NEED-8'> BudgetEfficiency : StakeholderNeed {
        doc /* The system shall provide effective cleaning within budget constraints without requiring additional cleaning staff or equipment. */
        stakeholder director : Director;
    }

    requirement <'NEED-9'> TeacherSatisfaction : StakeholderNeed {
        doc /* The system shall help keep teachers happy by reducing their cleaning workload. */
        stakeholder director : Director;
    }

    requirement <'NEED-3'> IntuitiveMaintenance : StakeholderNeed {
        doc /* The system shall have intuitive part replacement and require maintenance checks no more than quarterly. */
        stakeholder facilityHausmeister : FacilityHausmeister;
    }

    requirement <'NEED-4'> RepairInstructions : StakeholderNeed {
        doc /* The system shall provide clear, step-by-step repair instructions accessible to the service team. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-5'> DiagnosticSupport : StakeholderNeed {
        doc /* The system shall enable the service team to quickly diagnose faults through clear error messages or a maintenance app. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-6'> RemoteSupport : StakeholderNeed {
        doc /* The system shall allow the service team to access system logs or status remotely to troubleshoot issues without being on-site. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-10'> ProductManagerSupport : StakeholderNeed {
        doc /* Support the product development process. */
        stakeholder productManager : ProductManager;
    }

    requirement <'NEED-11'> MechanicalEngineerSupport : StakeholderNeed {
        doc /* Support the product development process. */
        stakeholder mechanicalEngineer : MechanicalEngineer;
    }

    requirement <'NEED-12'> SoftwareEngineerSupport : StakeholderNeed {
        doc /* Support the product development process. */
        stakeholder softwareEngineer : SoftwareEngineer;
    }
}
