// Generated from process/architecture.yaml by system_architecture.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// InfusionPumpArchitecture is InfusionPump with its chunks. An interface between two chunks
// is a connection. An interface to something outside the system is in the chunk's text.
package Architecture {
    private import Stakeholders::*;

    part def OperatorPanel {
        doc /* Takes the commands of the surgeon and the nurse and shows the state of the pump. Elements: TemperatureSetting, StartStopControl, Display. Covers: REQ-1, REQ-3. Outside the system: from Surgeon: target temperature. from Nurse: start and stop commands. */
    }

    part def Controller {
        doc /* Stores the set temperature, runs the control loop, and keeps the records. Elements: ControlLoop, RecordStore. Covers: REQ-1, REQ-2, REQ-3, REQ-4, REQ-5. Outside the system: to HospitalNetwork: procedure record (signal). */
    }

    part def ThermalUnit {
        doc /* Brings the fluid to the set temperature and measures it. Elements: HeatExchanger, TemperatureSensor. Covers: REQ-2, REQ-4. Outside the system: from OperatingRoom: ambient heat (energy). */
    }

    part def FluidPath {
        doc /* Holds the fluid and moves it to the patient. Elements: Reservoir, Pump, Tubing. Covers: REQ-3, REQ-4. Outside the system: to Patient: temperature-controlled fluid. from ServiceTechnician: replacement of worn parts. */
    }

    part def PowerUnit {
        doc /* Takes mains power and supplies the other chunks. Elements: PowerConverter. Outside the system: from PowerSupply: mains power. */
    }

    part def InfusionPumpArchitecture :> InfusionPump {
        doc /* The chunks of InfusionPump and the interfaces between them. */
        part operatorPanel : OperatorPanel;
        part controller : Controller;
        part thermalUnit : ThermalUnit;
        part fluidPath : FluidPath;
        part powerUnit : PowerUnit;

        connection targetTemperatureAndStartStopCommands connect operatorPanel to controller {
            doc /* target temperature and start/stop commands. */
        }
        connection heatingCommand connect controller to thermalUnit {
            doc /* heating command. */
        }
        connection measuredFluidTemperature connect thermalUnit to controller {
            doc /* measured fluid temperature. */
        }
        connection pumpSpeedCommand connect controller to fluidPath {
            doc /* pump speed command. */
        }
        connection fluid connect fluidPath to thermalUnit {
            doc /* fluid. */
        }
        connection electricalPower connect powerUnit to controller {
            doc /* electrical power. */
        }
        connection heatFromHeatExchanger connect thermalUnit to operatorPanel {
            doc /* heat from heat exchanger (energy, incidental). */
        }
    }
}
