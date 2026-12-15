// What is outside the system and interacts with it. The activity Define the
// system context reads and changes this file in place. Edits by hand are kept.
// SystemContext is the boundary. OperationalContext lists who has a stake.
package Context {
    private import Stakeholders::*;

    enum def FlowDirection {
        doc /* Which way an interaction crosses the boundary of the system. */
        enum intoSystem;
        enum outOfSystem;
        enum bothWays;
    }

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

    part def Classroom :> Environment {
    }

    part def Storage :> Environment {
    }

    part def Hallway :> Environment {
    }

    part def ChargingStation :> ExternalSystem {
    }

    part def MaintenanceApp :> ExternalSystem {
    }

    part def WasteDisposal :> ExternalSystem {
    }

    part def Toys :> Environment {
    }

    part def Shelves :> Environment {
    }

    part def SystemContext {
        doc Purpose /* An autonomous robotic system designed to clean day care classroom environments efficiently, detect and segregate small objects, identify safety hazards and equipment defects, and provide facility managers with comprehensive environmental monitoring and compliance documentation. */
        doc /* The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : DayCareVacuumCleaner;
        part cleaningPersonnel : CleaningPersonnel, Person;
        part teacher : Teacher, Person;
        part facilityTechnician : FacilityTechnician, Person;
        part serviceTeam : ServiceTeam, Person;
        part classroom : Classroom;
        part storage : Storage;
        part hallway : Hallway;
        part chargingStation : ChargingStation;
        part maintenanceApp : MaintenanceApp;
        part wasteDisposal : WasteDisposal;
        part toys : Toys;
        part shelves : Shelves;

        connection initiatesCleaningCyclesMonitorsOperationRetrievesSortedObjects connect cleaningPersonnel to system {
            doc /* Initiates cleaning cycles, monitors operation, retrieves sorted objects */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection providesFeedbackOnCleaningQualityAndClassroomSafetyObservations connect teacher to system {
            doc /* Provides feedback on cleaning quality and classroom safety observations */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection performsRoutineMaintenanceTroubleshootsFaultsAccessesDiagnosticData connect facilityTechnician to system {
            doc /* Performs routine maintenance, troubleshoots faults, accesses diagnostic data */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection receivesDiagnosticReportsPerformsRepairsUpdatesSystemSoftware connect serviceTeam to system {
            doc /* Receives diagnostic reports, performs repairs, updates system software */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection primaryOperationalEnvironmentRobotNavigatesCleansSurfacesDetectsHazards connect classroom to system {
            doc /* Primary operational environment; robot navigates, cleans surfaces, detects hazards */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection sourceOfReplacementComponentsAndMaintenanceSupplies connect storage to system {
            doc /* Source of replacement components and maintenance supplies */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection transitRouteBetweenClassroomsChargingLocation connect hallway to system {
            doc /* Transit route between classrooms; charging location */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection suppliesElectricalPowerForBatteryCharging connect chargingStation to system {
            doc /* Supplies electrical power for battery charging */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection receivesSystemStatusDataSendsMaintenanceAlertsAndSchedules connect maintenanceApp to system {
            doc /* Receives system status data; sends maintenance alerts and schedules */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection receivesCollectedDustAndDebrisForDisposal connect system to wasteDisposal {
            doc /* Receives collected dust and debris for disposal */
            attribute direction : FlowDirection = FlowDirection::outOfSystem;
        }
        connection objectsDetectedPhotographedAndSegregatedByTheRobot connect toys to system {
            doc /* Objects detected, photographed, and segregated by the robot */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection storageLocationsForSortedAndUnknownObjects connect system to shelves {
            doc /* Storage locations for sorted and unknown objects */
            attribute direction : FlowDirection = FlowDirection::outOfSystem;
        }
    }
}
