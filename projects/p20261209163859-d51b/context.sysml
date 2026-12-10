// Generated from process/context.yaml by context_diagram.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// SystemContext is the boundary. OperationalContext, written by
// stakeholder analysis, lists who has a stake. A part def that
// already exists is reused here and is not defined again.
package Context {
    private import Stakeholders::*;

    abstract part def ExternalEntity {
        doc /* Something outside the system of interest that interacts with it. */
    }

    abstract part def Person :> ExternalEntity {
        doc /* A person or role outside the system of interest. */
    }

    abstract part def ExternalSystem :> ExternalEntity {
        doc /* A device, software system, or utility outside the system of interest. */
    }

    abstract part def Environment :> ExternalEntity {
        doc /* A place or surroundings the system is used, stored, or transported in. */
    }

    part def FacilityTechnician :> Person {
        doc /* Performs routine maintenance, troubleshoots faults, accesses diagnostic data (both). */
    }

    part def Classroom :> Environment {
        doc /* Primary operational environment; robot navigates, cleans surfaces, detects hazards (both). */
    }

    part def Storage :> Environment {
        doc /* Source of replacement components and maintenance supplies (in). */
    }

    part def Hallway :> Environment {
        doc /* Transit route between classrooms; charging location (both). */
    }

    part def ChargingStation :> ExternalSystem {
        doc /* Supplies electrical power for battery charging (in). */
    }

    part def MaintenanceApp :> ExternalSystem {
        doc /* Receives system status data; sends maintenance alerts and schedules (both). */
    }

    part def WasteDisposal :> ExternalSystem {
        doc /* Receives collected dust and debris for disposal (out). */
    }

    part def Toys :> Environment {
        doc /* Objects detected, photographed, and segregated by the robot (in). */
    }

    part def Shelves :> Environment {
        doc /* Storage locations for sorted and unknown objects (out). */
    }

    part def SystemContext {
        doc /* An autonomous robotic system designed to clean day care classroom environments efficiently, detect and segregate small objects, identify safety hazards and equipment defects, and provide facility managers with comprehensive environmental monitoring and compliance documentation. The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : DayCareVacuumCleaner;
        part cleaningPersonnel : CleaningPersonnel;
        part teacher : Teacher;
        part facilityTechnician : FacilityTechnician;
        part serviceTeam : ServiceTeam;
        part classroom : Classroom;
        part storage : Storage;
        part hallway : Hallway;
        part chargingStation : ChargingStation;
        part maintenanceApp : MaintenanceApp;
        part wasteDisposal : WasteDisposal;
        part toys : Toys;
        part shelves : Shelves;

        connection initiatesCleaningCyclesMonitorsOperationRetrievesSortedObjects connect cleaningPersonnel to system {
            doc /* Initiates cleaning cycles, monitors operation, retrieves sorted objects (both). */
        }
        connection providesFeedbackOnCleaningQualityAndClassroomSafetyObservations connect teacher to system {
            doc /* Provides feedback on cleaning quality and classroom safety observations (in). */
        }
        connection performsRoutineMaintenanceTroubleshootsFaultsAccessesDiagnosticData connect facilityTechnician to system {
            doc /* Performs routine maintenance, troubleshoots faults, accesses diagnostic data (both). */
        }
        connection receivesDiagnosticReportsPerformsRepairsUpdatesSystemSoftware connect serviceTeam to system {
            doc /* Receives diagnostic reports, performs repairs, updates system software (both). */
        }
        connection primaryOperationalEnvironmentRobotNavigatesCleansSurfacesDetectsHazards connect classroom to system {
            doc /* Primary operational environment; robot navigates, cleans surfaces, detects hazards (both). */
        }
        connection sourceOfReplacementComponentsAndMaintenanceSupplies connect storage to system {
            doc /* Source of replacement components and maintenance supplies (in). */
        }
        connection transitRouteBetweenClassroomsChargingLocation connect hallway to system {
            doc /* Transit route between classrooms; charging location (both). */
        }
        connection suppliesElectricalPowerForBatteryCharging connect chargingStation to system {
            doc /* Supplies electrical power for battery charging (in). */
        }
        connection receivesSystemStatusDataSendsMaintenanceAlertsAndSchedules connect maintenanceApp to system {
            doc /* Receives system status data; sends maintenance alerts and schedules (both). */
        }
        connection receivesCollectedDustAndDebrisForDisposal connect system to wasteDisposal {
            doc /* Receives collected dust and debris for disposal (out). */
        }
        connection objectsDetectedPhotographedAndSegregatedByTheRobot connect toys to system {
            doc /* Objects detected, photographed, and segregated by the robot (in). */
        }
        connection storageLocationsForSortedAndUnknownObjects connect system to shelves {
            doc /* Storage locations for sorted and unknown objects (out). */
        }
    }
}
