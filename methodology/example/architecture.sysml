// Generated from process/architecture.yaml by system_architecture.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// InfusionPumpArchitecture is InfusionPump with its subsystems; a subsystem holds its
// components. An interface inside the system is a connection. An interface to something
// outside the system is in the text of the subsystem or component that carries it.
package Architecture {
    private import Stakeholders::*;

    part def OperatorPanel {
        doc /* Takes the commands of the surgeon and the nurse and shows the state of the pump. Components not modeled yet: Temperature setting, Start and stop control, Display. Covers: REQ-1, REQ-6. Outside the system: from Surgeon: Target temperature (signal). from Nurse: Start and stop commands (signal). */
    }

    part def Controller {
        doc /* Stores the set temperature, runs the control loop, and keeps the records. Components not modeled yet: Control loop, Record store. Covers: REQ-1, REQ-2, REQ-3, REQ-4, REQ-6. Outside the system: from HospitalNetwork: Procedure record (signal). */
    }

    part def ThermalUnit {
        doc /* Brings the fluid to the set temperature and measures it. Components not modeled yet: Heat exchanger, Temperature sensor. Covers: REQ-2, REQ-5. Outside the system: from OperatingRoom: Ambient heat (energy). */
    }

    part def FluidPath {
        doc /* Holds the fluid and moves it to the patient. Components not modeled yet: Reservoir, Pump, Tubing. Covers: REQ-6. Outside the system: to Patient: Temperature-controlled fluid (material). from ServiceTechnician: Replacement of the parts that wear (material). */
    }

    part def PowerUnit {
        doc /* Takes mains power and supplies the other subsystems. Components not modeled yet: Power converter. Outside the system: from PowerSupply: Mains power (energy). */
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
