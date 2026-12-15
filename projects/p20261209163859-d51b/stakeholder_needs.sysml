// What each stakeholder needs. The activity Define stakeholder needs reads and
// changes this file in place. Edits by hand are kept.
package StakeholderNeeds {
    private import ScalarValues::*;
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
        subject system : DayCareVacuumCleaner;
        attribute statement : String {
            doc /* The stakeholder's own words the need was interpreted from. */
        }
    }

    requirement <'NEED-2'> ReducedWorkload : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must reduce manual cleaning effort and physical workload for cleaning personnel. */
        stakeholder cleaningPersonnel : CleaningPersonnel;
    }

    requirement <'NEED-12'> ToysPutAway : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must put toys found on the floor back on the shelves, so that staff do not have to tidy up before cleaning. */
        attribute :>> statement = "The system must put toys found on the floor back on the shelves, so that staff do not have to tidy up before cleaning.";
        stakeholder cleaningPersonnel : CleaningPersonnel;
    }

    requirement <'NEED-1'> QuickCleanup : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must enable rapid and thorough classroom cleaning to minimize disruption to teaching schedules. */
        stakeholder teacher : Teacher;
    }

    requirement <'NEED-10'> QuietOperation : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must clean without disturbing children during naps, play and lessons. */
        attribute :>> statement = "The system must clean without disturbing children during naps, play and lessons.";
        stakeholder teacher : Teacher;
    }

    requirement <'NEED-11'> SafeAroundChildren : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must not injure children or create new hazards when it moves in a room where children are present. */
        attribute :>> statement = "The system must not injure children or create new hazards when it moves in a room where children are present.";
        stakeholder teacher : Teacher;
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

    requirement <'NEED-7a'> ChildSafety : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must reliably detect safety hazards in the classroom environment to protect children. */
        stakeholder schoolDirector : SchoolDirector;
    }

    requirement <'NEED-7b'> ComplianceDocumentation : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must document detected defects and safety issues for compliance reporting. */
        stakeholder schoolDirector : SchoolDirector;
    }

    requirement <'NEED-8a'> CostEffectiveness : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must operate cost-effectively over its lifecycle. */
        stakeholder schoolDirector : SchoolDirector;
    }

    requirement <'NEED-8b'> MaintenanceCostReduction : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must minimize maintenance and repair costs. */
        stakeholder schoolDirector : SchoolDirector;
    }

    requirement <'NEED-9'> TeacherSatisfaction : StakeholderNeed {
        subject system : DayCareVacuumCleaner;
        doc /* The system must enhance the classroom environment and teacher satisfaction through effective cleaning and safety monitoring. */
        stakeholder schoolDirector : SchoolDirector;
    }
}
