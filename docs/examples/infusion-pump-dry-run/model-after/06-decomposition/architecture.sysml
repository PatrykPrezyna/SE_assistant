// Generated from process/architecture.yaml by system_architecture.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// InfusionPumpArchitecture is InfusionPump with its chunks. An interface between two chunks
// is a connection. An interface to something outside the system is in the chunk's text.
package Architecture {
    private import Stakeholders::*;

    part def OperatorPanel {
        doc /* Takes the commands of the surgeon and the nurse and shows the state of the pump. Elements: TemperatureSetting, StartStopControl, Display. Covers: REQ-1, REQ-3. */
    }

    part def Controller {
        doc /* Stores the set temperature, runs the control loop, and keeps the records. Elements: ControlLoop, RecordStore. Covers: REQ-1, REQ-2, REQ-3, REQ-4, REQ-5. */
    }

    part def ThermalUnit {
        doc /* Brings the fluid to the set temperature and measures it. Elements: HeatExchanger, TemperatureSensor. Covers: REQ-2, REQ-4. */
    }

    part def FluidPath {
        doc /* Holds the fluid and moves it to the patient. Elements: Reservoir, Pump, Tubing. Covers: REQ-3, REQ-4. */
    }

    part def PowerUnit {
        doc /* Takes mains power and supplies the other chunks. Elements: PowerConverter. */
    }

    part def InfusionPumpArchitecture :> InfusionPump {
        doc /* The chunks of InfusionPump and the interfaces between them. */
        part operatorPanel : OperatorPanel;
        part controller : Controller;
        part thermalUnit : ThermalUnit;
        part fluidPath : FluidPath;
        part powerUnit : PowerUnit;
    }
}
