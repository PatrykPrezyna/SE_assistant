// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
        subject system : DayCareVacuumCleaner;
    }

    requirement <'NEED-2'> ReducedWorkload : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must reduce manual cleaning effort and physical workload for cleaning personnel. */
        stakeholder cleaningPersonnel : CleaningPersonnel;
    }

    requirement <'NEED-1'> QuickCleanup : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must enable rapid and thorough classroom cleaning to minimize disruption to teaching schedules. */
        stakeholder teacher : Teacher;
    }

    requirement <'NEED-7a'> ChildSafety : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must reliably detect safety hazards in the classroom environment to protect children. */
        stakeholder shoolDirectors : ShoolDirectors;
    }

    requirement <'NEED-7b'> ComplianceDocumentation : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must document detected defects and safety issues for compliance reporting. */
        stakeholder shoolDirectors : ShoolDirectors;
    }

    requirement <'NEED-8a'> CostEffectiveness : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must operate cost-effectively over its lifecycle. */
        stakeholder shoolDirectors : ShoolDirectors;
    }

    requirement <'NEED-8b'> MaintenanceCostReduction : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must minimize maintenance and repair costs. */
        stakeholder shoolDirectors : ShoolDirectors;
    }

    requirement <'NEED-9'> TeacherSatisfaction : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must enhance the classroom environment and teacher satisfaction through effective cleaning and safety monitoring. */
        stakeholder shoolDirectors : ShoolDirectors;
    }

    requirement <'NEED-3'> IntuitiveMaintenance : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must provide intuitive maintenance interfaces and clear procedures for routine maintenance tasks. */
        stakeholder facilityTechnician : FacilityTechnician;
    }

    requirement <'NEED-13'> ApplianceSafetyCompliance : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The product must meet the safety rules for electrical appliances, including robotic cleaners, before it may be sold. */
        stakeholder productSafetyAuthority : ProductSafetyAuthority;
    }

    requirement <'NEED-4'> RepairInstructions : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must provide comprehensive repair instructions and service documentation. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-5a'> FaultIdentification : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must provide clear diagnostic information to identify faults quickly. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-5b'> RemoteDiagnostics : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must enable remote diagnostics without on-site visits when possible. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-6a'> RemoteGuidance : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must support remote troubleshooting and guidance for service personnel. */
        stakeholder serviceTeam : ServiceTeam;
    }

    requirement <'NEED-6b'> RemoteMonitoring : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must enable remote monitoring of system status and performance. */
        stakeholder serviceTeam : ServiceTeam;
    }
}
