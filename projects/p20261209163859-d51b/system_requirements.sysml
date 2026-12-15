// Generated from process/system_requirements.yaml by system_requirements.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
package SystemRequirements {
    private import RequirementDerivation::*;
    private import Stakeholders::*;
    private import StakeholderNeeds::*;

    requirement def SystemRequirement {
        doc /* An observable property of the system of interest, derived from a stakeholder need. */
        subject system : DayCareVacuumCleaner;
    }

    requirement <'REQ-1'> AutonomousCleanup : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall clean a typical classroom autonomously in 30 minutes or less. */
    }

    #derivation connection {
        end #original ::> QuickCleanup;
        end #derive ::> AutonomousCleanup;
    }

    requirement <'REQ-2'> EfficientCleaning : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall clean classroom floors with at least 90% efficiency to reduce cleaning personnel workload. */
    }

    #derivation connection {
        end #original ::> ReducedWorkload;
        end #derive ::> EfficientCleaning;
    }

    requirement <'REQ-3'> ToyDetection : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall detect and sort small toys and objects from the floor. */
    }

    #derivation connection {
        end #original ::> QuickCleanup;
        end #derive ::> ToyDetection;
    }

    requirement <'REQ-4'> SafetyHazardDetection : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall detect safety hazards such as broken toys, sharp objects, or damaged furniture. */
    }

    #derivation connection {
        end #original ::> ChildSafety;
        end #derive ::> SafetyHazardDetection;
    }

    requirement <'REQ-5'> DefectDocumentation : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall document detected defects and safety hazards with photos and send reports to the Director. */
    }

    #derivation connection {
        end #original ::> ComplianceDocumentation;
        end #derive ::> DefectDocumentation;
    }

    requirement <'REQ-6'> IntuitiveParts : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall have intuitive, easy-to-replace parts for maintenance by facility personnel. */
    }

    #derivation connection {
        end #original ::> IntuitiveMaintenance;
        end #derive ::> IntuitiveParts;
    }

    requirement <'REQ-7'> QuarterlyMaintenance : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall require maintenance no more than quarterly. */
    }

    #derivation connection {
        end #original ::> IntuitiveMaintenance;
        end #derive ::> QuarterlyMaintenance;
    }

    requirement <'REQ-8'> ServiceRepairGuide : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall provide clear, step-by-step repair instructions accessible to the service team. */
    }

    #derivation connection {
        end #original ::> RepairInstructions;
        end #derive ::> ServiceRepairGuide;
    }

    requirement <'REQ-9'> FaultDiagnosis : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall enable quick fault diagnosis through clear error messages or a maintenance app. */
    }

    #derivation connection {
        end #original ::> FaultIdentification;
        end #derive ::> FaultDiagnosis;
    }

    requirement <'REQ-10'> RemoteTroubleshooting : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall allow remote access to system logs and status for troubleshooting without on-site presence. */
    }

    #derivation connection {
        end #original ::> RemoteGuidance;
        end #derive ::> RemoteTroubleshooting;
    }

    requirement <'REQ-11'> CostEffective : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall be cost-effective to operate and maintain within day care budget constraints. */
    }

    #derivation connection {
        end #original ::> CostEffectiveness;
        end #derive ::> CostEffective;
    }

    requirement <'REQ-12'> TeacherWorkloadReduction : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall reduce teacher workload by at least 50% compared to manual cleaning. */
    }

    #derivation connection {
        end #original ::> TeacherSatisfaction;
        end #derive ::> TeacherWorkloadReduction;
    }

    requirement <'REQ-13'> RemoteFaultReadout : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall send its fault codes and sensor readings to the MaintenanceApp, so that the service team can diagnose a fault without a site visit. */
    }

    #derivation connection {
        end #original ::> RemoteDiagnostics;
        end #derive ::> RemoteFaultReadout;
    }

    requirement <'REQ-14'> RemoteStatusReporting : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall report its operating status and cleaning performance to the MaintenanceApp after every cleaning cycle. */
    }

    #derivation connection {
        end #original ::> RemoteMonitoring;
        end #derive ::> RemoteStatusReporting;
    }

    requirement <'REQ-15'> ToolFreeWearParts : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall allow the FacilityTechnician to replace every wear part without tools and without a service visit. */
    }

    #derivation connection {
        end #original ::> MaintenanceCostReduction;
        end #derive ::> ToolFreeWearParts;
    }

    requirement <'REQ-16'> ApplianceSafetyStandard : SystemRequirement {
        subject system : DayCareVacuumCleaner;
        doc /* The DayCareVacuumCleaner shall comply with IEC 60335-2-2, the safety standard for vacuum cleaners, robotic cleaners included. */
    }

    #derivation connection {
        end #original ::> ApplianceSafetyCompliance;
        end #derive ::> ApplianceSafetyStandard;
    }
}
