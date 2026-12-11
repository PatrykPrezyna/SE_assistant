// Generated from process/architecture.yaml by system_architecture.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// DayCareVacuumCleanerArchitecture is DayCareVacuumCleaner with its subsystems; a subsystem holds its
// components. An interface inside the system is a connection. An interface to something
// outside the system is in the text of the subsystem or component that carries it.
package Architecture {
    private import Stakeholders::*;
    private import SystemRequirements::*;

    part def CleaningMechanism {
        doc /* Vacuums debris and cleans floors. Covers: REQ-1, REQ-2. Outside the system: to Classroom: Debris removed from floor (material). to WasteDisposal: Collected debris disposed (material). */
        part vacuumMotor : VacuumMotor;
        part brushAssembly : BrushAssembly;
        part dustBin : DustBin;
        satisfy 'REQ-1';
        satisfy 'REQ-2';
    }

    part def VacuumMotor {
        doc /* Generates suction. Covers: REQ-1, REQ-2. */
        satisfy 'REQ-1';
        satisfy 'REQ-2';
    }

    part def BrushAssembly {
        doc /* Agitates and collects debris. Covers: REQ-1, REQ-2. */
        satisfy 'REQ-1';
        satisfy 'REQ-2';
    }

    part def DustBin {
        doc /* Stores collected debris. Covers: REQ-1, REQ-2. */
        satisfy 'REQ-1';
        satisfy 'REQ-2';
    }

    part def DetectionSystem {
        doc /* Identifies toys, hazards, and defects. Covers: REQ-3, REQ-4, REQ-5. Outside the system: to Classroom: Visual/sensor scanning of environment (signal). */
        part camera : Camera;
        part lidarSensor : LidarSensor;
        part processingUnit : ProcessingUnit;
        part imageDatabase : ImageDatabase;
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
    }

    part def Camera {
        doc /* Captures visual data. Covers: REQ-3, REQ-4, REQ-5. */
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
    }

    part def LidarSensor {
        doc /* Maps environment and detects objects. Covers: REQ-3, REQ-4, REQ-5. */
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
    }

    part def ProcessingUnit {
        doc /* Analyzes sensor data and identifies toys/hazards. Covers: REQ-3, REQ-4, REQ-5. */
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
    }

    part def ImageDatabase {
        doc /* Stores reference images for comparison. Covers: REQ-3, REQ-4, REQ-5. */
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
    }

    part def NavigationSystem {
        doc /* Moves autonomously and maps the environment. Covers: REQ-1. Outside the system: to Classroom: Movement through space (energy). */
        part wheelMotors : WheelMotors;
        part positioningSystem : PositioningSystem;
        part mappingAlgorithm : MappingAlgorithm;
        satisfy 'REQ-1';
    }

    part def WheelMotors {
        doc /* Propels the system. Covers: REQ-1. */
        satisfy 'REQ-1';
    }

    part def PositioningSystem {
        doc /* Tracks location and orientation. Covers: REQ-1. */
        satisfy 'REQ-1';
    }

    part def MappingAlgorithm {
        doc /* Creates and updates environment map. Covers: REQ-1. */
        satisfy 'REQ-1';
    }

    part def ControlSystem {
        doc /* Coordinates all functions and makes decisions. Covers: REQ-6, REQ-7, REQ-8, REQ-9, REQ-10, REQ-11, REQ-12. Outside the system: to ChargingStation: Power received (energy). to MaintenanceApp: Diagnostic data and remote commands (signal). */
        part decisionEngine : DecisionEngine;
        part maintenanceInterface : MaintenanceInterface;
        part remoteSupportModule : RemoteSupportModule;
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-8';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
        satisfy 'REQ-11';
        satisfy 'REQ-12';
    }

    part def DecisionEngine {
        doc /* Coordinates all functions. Covers: REQ-6, REQ-7, REQ-8, REQ-9, REQ-10, REQ-11, REQ-12. */
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-8';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
        satisfy 'REQ-11';
        satisfy 'REQ-12';
    }

    part def MaintenanceInterface {
        doc /* Provides diagnostics and logging. Covers: REQ-6, REQ-7, REQ-8, REQ-9, REQ-10, REQ-11, REQ-12. */
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-8';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
        satisfy 'REQ-11';
        satisfy 'REQ-12';
    }

    part def RemoteSupportModule {
        doc /* Enables remote troubleshooting. Covers: REQ-6, REQ-7, REQ-8, REQ-9, REQ-10, REQ-11, REQ-12. */
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-8';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
        satisfy 'REQ-11';
        satisfy 'REQ-12';
    }

    part def DayCareVacuumCleanerArchitecture :> DayCareVacuumCleaner {
        doc /* The subsystems of DayCareVacuumCleaner and the interfaces between its parts. */
        part cleaningMechanism : CleaningMechanism;
        part detectionSystem : DetectionSystem;
        part navigationSystem : NavigationSystem;
        part controlSystem : ControlSystem;

        connection controlSignalsToStartStopVacuumAndBrush connect cleaningMechanism to controlSystem {
            doc /* Control signals to start/stop vacuum and brush (signal). */
        }
        connection sensorDataToysHazardsDefectsDetected connect detectionSystem to controlSystem {
            doc /* Sensor data (toys, hazards, defects detected) (signal). */
        }
        connection navigationCommandsAndLocationFeedback connect navigationSystem to controlSystem {
            doc /* Navigation commands and location feedback (signal). */
        }
        connection coordinationSignalsForMovementDuringCleaning connect cleaningMechanism to navigationSystem {
            doc /* Coordination signals for movement during cleaning (signal). */
        }
        connection objectLocationsToGuideNavigation connect detectionSystem to navigationSystem {
            doc /* Object locations to guide navigation (signal). */
        }
    }
}
