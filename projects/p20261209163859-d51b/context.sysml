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
        doc /* Maintains and repairs the robot. */
    }

    part def Classroom :> Environment {
        doc /* Robot cleans and operates. */
    }

    part def Storage :> Environment {
        doc /* Provides spare parts and tools. */
    }

    part def Hallway :> Environment {
        doc /* Robot moves through and charges. */
    }

    part def ChargingStation :> ExternalSystem {
        doc /* Provides power. */
    }

    part def MaintenanceApp :> ExternalSystem {
        doc /* Sends maintenance reminders and schedules. */
    }

    part def WasteDisposal :> ExternalSystem {
        doc /* Receives dirt and debris. */
    }

    part def Toys :> Environment {
        doc /* Robot picks up and sorts. */
    }

    part def Shelves :> Environment {
        doc /* Robot places sorted toys. */
    }

    part def SystemContext {
        doc /* Clean day care classrooms thoroughly, sort small toys, and detect defects and safety hazards for children. The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : DayCareVacuumCleaner;
        part teacher : Teacher;
        part cleaningPersonnel : CleaningPersonnel;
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

        connection operatesTheRobot connect teacher to system {
            doc /* Operates the robot. */
        }
        connection operatesTheRobot2 connect cleaningPersonnel to system {
            doc /* Operates the robot. */
        }
        connection maintainsAndRepairsTheRobot connect facilityTechnician to system {
            doc /* Maintains and repairs the robot. */
        }
        connection performsMajorRepairs connect serviceTeam to system {
            doc /* Performs major repairs. */
        }
        connection robotCleansAndOperates connect classroom to system {
            doc /* Robot cleans and operates. */
        }
        connection providesSparePartsAndTools connect storage to system {
            doc /* Provides spare parts and tools. */
        }
        connection robotMovesThroughAndCharges connect hallway to system {
            doc /* Robot moves through and charges. */
        }
        connection providesPower connect chargingStation to system {
            doc /* Provides power. */
        }
        connection sendsMaintenanceRemindersAndSchedules connect maintenanceApp to system {
            doc /* Sends maintenance reminders and schedules. */
        }
        connection receivesDirtAndDebris connect wasteDisposal to system {
            doc /* Receives dirt and debris. */
        }
        connection robotPicksUpAndSorts connect toys to system {
            doc /* Robot picks up and sorts. */
        }
        connection robotPlacesSortedToys connect shelves to system {
            doc /* Robot places sorted toys. */
        }
    }
}
