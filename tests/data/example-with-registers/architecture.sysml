// Generated from process/architecture.yaml by system_architecture.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// InfusionPumpArchitecture is InfusionPump with its subsystems; a subsystem holds its
// components. An interface inside the system is a connection. An interface to something
// outside the system is kept in the register (process/architecture.yaml).
package Architecture {
    private import Stakeholders::*;
    private import SystemRequirements::*;

    part def OperatorPanel {
        doc /* Takes the commands of the surgeon and the nurse and shows the state of the pump. Components not modeled yet: Temperature setting, Start and stop control, Display. */
        satisfy 'REQ-1';
        satisfy 'REQ-6';
    }

    part def Controller {
        doc /* Stores the set temperature, runs the control loop, and keeps the records. Components not modeled yet: Control loop, Record store. */
        satisfy 'REQ-1';
        satisfy 'REQ-2';
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-6';
    }

    part def ThermalUnit {
        doc /* Brings the fluid to the set temperature and measures it. Components not modeled yet: Heat exchanger, Temperature sensor. */
        satisfy 'REQ-2';
        satisfy 'REQ-5';
    }

    part def FluidPath {
        doc /* Holds the fluid and moves it to the patient. Components not modeled yet: Reservoir, Pump, Tubing. */
        satisfy 'REQ-6';
    }

    part def PowerUnit {
        doc /* Takes mains power and supplies the other subsystems. Components not modeled yet: Power converter. */
    }

    part def InfusionPumpArchitecture :> InfusionPump {
        doc /* The subsystems of InfusionPump and the interfaces between its parts. */
        part operatorPanel : OperatorPanel;
        part controller : Controller;
        part thermalUnit : ThermalUnit;
        part fluidPath : FluidPath;
        part powerUnit : PowerUnit;

        connection targetTemperatureAndTheStartAndStopCommands connect operatorPanel to controller {
            doc /* Target temperature and the start and stop commands (signal). */
        }
        connection heatingCommand connect controller to thermalUnit {
            doc /* Heating command (signal). */
        }
        connection measuredFluidTemperature connect thermalUnit to controller {
            doc /* Measured fluid temperature (signal). */
        }
        connection pumpSpeedCommand connect controller to fluidPath {
            doc /* Pump speed command (signal). */
        }
        connection fluid connect fluidPath to thermalUnit {
            doc /* Fluid (material). */
        }
        connection electricalPower connect powerUnit to controller {
            doc /* Electrical power (energy). */
        }
        connection heatFromTheHeatExchanger connect thermalUnit to operatorPanel {
            doc /* Heat from the heat exchanger (energy, incidental). */
        }
    }
}
