// The parts of the system and what they exchange. The activities Decompose
// the system and Define the interfaces read and change this file in place.
// Edits by hand are kept.
package Architecture {
    private import Stakeholders::*;
    private import SystemRequirements::*;
    private import Context::*;

    enum def InterfaceKind {
        doc /* What passes through an interface. */
        enum material;
        enum energy;
        enum signal;
        enum mechanical;
    }

    part def CleaningMechanism {
        doc /* Vacuums the floor and removes dust and debris. */
        part vacuumMotor : VacuumMotor;
        part brushAssembly : BrushAssembly;
        part dustBin : DustBin;
        satisfy 'REQ-1';
        satisfy 'REQ-2';
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-15';
        satisfy 'REQ-17';
    }

    part def VacuumMotor {
        doc /* Drives the suction to pick up dust and debris. */
        satisfy 'REQ-2';
        satisfy 'REQ-17';
    }

    part def BrushAssembly {
        doc /* Loosens and sweeps dust and debris toward the suction inlet. */
        satisfy 'REQ-2';
        satisfy 'REQ-15';
    }

    part def DustBin {
        doc /* Collects and stores dust and debris until emptied. */
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-15';
    }

    part def DetectionSystem {
        doc /* Detects toys, hazards, and obstacles using cameras and sensors. */
        part camera : Camera;
        part lidarSensor : LidarSensor;
        part processingUnit : ProcessingUnit;
        part imageDatabase : ImageDatabase;
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
        satisfy 'REQ-18';
        satisfy 'REQ-19';
    }

    part def Camera {
        doc /* Captures images to identify toys and safety hazards. */
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
    }

    part def LidarSensor {
        doc /* Detects people and obstacles at close range. */
        satisfy 'REQ-18';
    }

    part def ProcessingUnit {
        doc /* Analyzes sensor data to identify toys and hazards. */
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-19';
    }

    part def ImageDatabase {
        doc /* Stores reference images of toys and hazards for recognition. */
        satisfy 'REQ-3';
    }

    part def NavigationSystem {
        doc /* Plans and executes movement through the classroom. */
        part wheelMotors : WheelMotors;
        part positioningSystem : PositioningSystem;
        part mappingAlgorithm : MappingAlgorithm;
        satisfy 'REQ-1';
        satisfy 'REQ-18';
    }

    part def WheelMotors {
        doc /* Drive the wheels to move the robot. */
        satisfy 'REQ-18';
    }

    part def PositioningSystem {
        doc /* Tracks the robot's location in the classroom. */
        satisfy 'REQ-1';
    }

    part def MappingAlgorithm {
        doc /* Plans efficient cleaning paths through the classroom. */
        satisfy 'REQ-1';
    }

    part def ControlSystem {
        doc /* Coordinates all subsystems and manages remote communication. */
        part decisionEngine : DecisionEngine;
        part maintenanceInterface : MaintenanceInterface;
        part remoteSupportModule : RemoteSupportModule;
        part wirelessModule : WirelessModule;
        satisfy 'REQ-5';
        satisfy 'REQ-8';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
        satisfy 'REQ-11';
        satisfy 'REQ-12';
        satisfy 'REQ-13';
        satisfy 'REQ-14';
    }

    part def DecisionEngine {
        doc /* Makes decisions on cleaning strategy and toy handling. */
        satisfy 'REQ-12';
    }

    part def MaintenanceInterface {
        doc /* Provides local interface for maintenance and diagnostics. */
        satisfy 'REQ-8';
        satisfy 'REQ-9';
    }

    part def RemoteSupportModule {
        doc /* Enables remote troubleshooting and guidance. */
        satisfy 'REQ-10';
        satisfy 'REQ-13';
    }

    part def WirelessModule {
        doc /* Sends reports and status to the MaintenanceApp and receives remote commands. */
        satisfy 'REQ-5';
        satisfy 'REQ-13';
        satisfy 'REQ-14';
    }

    part def PowerSystem {
        doc /* Stores and distributes electrical energy and docks with the charging station. */
        part battery : Battery;
        part chargingContacts : ChargingContacts;
        part powerManagement : PowerManagement;
        satisfy 'REQ-1';
        satisfy 'REQ-16';
    }

    part def Battery {
        doc /* Stores energy for one full cleaning cycle. */
        satisfy 'REQ-1';
    }

    part def ChargingContacts {
        doc /* Connect to the charging station for charging. */
        satisfy 'REQ-16';
    }

    part def PowerManagement {
        doc /* Distributes power and protects against overcurrent and overheating. */
        satisfy 'REQ-16';
    }

    part def ToyHandling {
        doc /* Picks up toys and objects and places them on the shelves. */
        part gripperArm : GripperArm;
        part objectTray : ObjectTray;
        satisfy 'REQ-19';
    }

    part def GripperArm {
        doc /* Grasps and lifts toys and small objects. */
        satisfy 'REQ-19';
    }

    part def ObjectTray {
        doc /* Holds picked-up objects while the robot drives to a shelf. */
        satisfy 'REQ-19';
    }

    part def DayCareVacuumCleanerArchitecture :> DayCareVacuumCleaner {
        doc /* The subsystems of DayCareVacuumCleaner and the interfaces between its parts. */
        part cleaningMechanism : CleaningMechanism;
        part detectionSystem : DetectionSystem;
        part navigationSystem : NavigationSystem;
        part controlSystem : ControlSystem;
        part powerSystem : PowerSystem;
        part toyHandling : ToyHandling;
        connection sensorDataToysHazardsDefectsDetected connect detectionSystem to controlSystem {
            doc /* Sensor data (toys, hazards, defects detected) */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection navigationCommandsAndLocationFeedback connect navigationSystem to controlSystem {
            doc /* Navigation commands and location feedback */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection coordinationSignalsForMovementDuringCleaning connect cleaningMechanism to navigationSystem {
            doc /* Coordination signals for movement during cleaning */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection objectLocationsToGuideNavigation connect detectionSystem to navigationSystem {
            doc /* Object locations to guide navigation */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection electricalPower connect powerSystem to controlSystem {
            doc /* Electrical power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection electricalPower2 connect powerSystem to cleaningMechanism {
            doc /* Electrical power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection electricalPower3 connect powerSystem to navigationSystem {
            doc /* Electrical power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection gripAndPlaceCommands connect controlSystem to toyHandling {
            doc /* Grip and place commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection objectPositionAndType connect detectionSystem to toyHandling {
            doc /* Object position and type */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection startAndStopCommands connect controlSystem to cleaningMechanism {
            doc /* Start and stop commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
    }

    part def DayCareVacuumCleanerInContext :> SystemContext {
        doc /* The system in its context: which part takes part in each interaction. */
        part :>> system : DayCareVacuumCleanerArchitecture;

        connection debrisRemovedFromFloor connect system.cleaningMechanism to classroom {
            doc /* Debris removed from floor */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
        connection movementThroughSpace connect system.navigationSystem to classroom {
            doc /* Movement through space */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection visualSensorScanningOfEnvironment connect system.detectionSystem to classroom {
            doc /* Visual/sensor scanning of environment */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection chargingCurrent connect chargingStation to system.powerSystem {
            doc /* Charging current */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection diagnosticDataAndRemoteCommands connect system.controlSystem to maintenanceApp {
            doc /* Diagnostic data and remote commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection collectedDebrisDisposed connect system.cleaningMechanism to wasteDisposal {
            doc /* Collected debris disposed */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
        connection startAndStopCommandsAndCleaningScheduleInStatusAndAlertsOut connect cleaningPersonnel to system.controlSystem {
            doc /* start and stop commands and cleaning schedule in, status and alerts out */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection quietModeAndNoGoZoneSettingsInHazardAlertsOut connect teacher to system.controlSystem {
            doc /* quiet mode and no-go zone settings in, hazard alerts out */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection dustBinEmptiedFiltersAndBrushesReplaced connect facilityTechnician to system.cleaningMechanism {
            doc /* dust bin emptied, filters and brushes replaced */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
        connection diagnosticReportsOutSoftwareUpdatesIn connect serviceTeam to system.controlSystem {
            doc /* diagnostic reports out, software updates in */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection theClosetWhereTheRobotIsParkedBetweenCleaningRuns connect storage to system.navigationSystem {
            doc /* the closet where the robot is parked between cleaning runs */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection drivingRouteBetweenClassrooms connect hallway to system.navigationSystem {
            doc /* driving route between classrooms */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection toysPickedUpFromTheFloor connect toys to system.toyHandling {
            doc /* toys picked up from the floor */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
        connection toysAndUnknownObjectsPlacedOnTheShelves connect shelves to system.toyHandling {
            doc /* toys and unknown objects placed on the shelves */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
    }
}
