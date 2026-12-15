// The parts of the system and what they exchange. The activities Decompose
// the system and Define the interfaces read and change this file in place.
// Edits by hand are kept.
package Architecture {
    private import ScalarValues::*;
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

    part def OperatorPanel {
        doc /* Takes the commands of the surgeon and the nurse and shows the state of the pump. */
        doc NotModeledYet1 /* Temperature setting */
        doc NotModeledYet2 /* Start and stop control */
        doc NotModeledYet3 /* Display */
        satisfy 'REQ-1';
        satisfy 'REQ-6';
    }

    part def Controller {
        doc /* Stores the set temperature, runs the control loop, and keeps the records. */
        doc NotModeledYet1 /* Control loop */
        doc NotModeledYet2 /* Record store */
        satisfy 'REQ-1';
        satisfy 'REQ-2';
        satisfy 'REQ-3';
        satisfy 'REQ-4';
        satisfy 'REQ-6';
    }

    part def ThermalUnit {
        doc /* Brings the fluid to the set temperature and measures it. */
        doc NotModeledYet1 /* Heat exchanger */
        doc NotModeledYet2 /* Temperature sensor */
        satisfy 'REQ-2';
        satisfy 'REQ-5';
    }

    part def FluidPath {
        doc /* Holds the fluid and moves it to the patient. */
        doc NotModeledYet1 /* Reservoir */
        doc NotModeledYet2 /* Pump */
        doc NotModeledYet3 /* Tubing */
        satisfy 'REQ-6';
    }

    part def PowerUnit {
        doc /* Takes mains power and supplies the other subsystems. */
        doc NotModeledYet1 /* Power converter */
    }

    part def InfusionPumpArchitecture :> InfusionPump {
        doc /* The subsystems of InfusionPump and the interfaces between its parts. */
        part operatorPanel : OperatorPanel;
        part controller : Controller;
        part thermalUnit : ThermalUnit;
        part fluidPath : FluidPath;
        part powerUnit : PowerUnit;

        connection targetTemperatureAndTheStartAndStopCommands connect operatorPanel to controller {
            doc /* Target temperature and the start and stop commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection heatingCommand connect controller to thermalUnit {
            doc /* Heating command */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection measuredFluidTemperature connect thermalUnit to controller {
            doc /* Measured fluid temperature */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection pumpSpeedCommand connect controller to fluidPath {
            doc /* Pump speed command */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection fluid connect fluidPath to thermalUnit {
            doc /* Fluid */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
        connection electricalPower connect powerUnit to controller {
            doc /* Electrical power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection heatFromTheHeatExchanger connect thermalUnit to operatorPanel {
            doc /* Heat from the heat exchanger */
            attribute kind : InterfaceKind = InterfaceKind::energy;
            attribute incidental : Boolean = true;
        }
    }

    part def InfusionPumpInContext :> SystemContext {
        doc /* The system in its context: which part takes part in each interaction. */
        part :>> system : InfusionPumpArchitecture;

        connection targetTemperature connect surgeon to system.operatorPanel {
            doc /* Target temperature */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection startAndStopCommands connect nurse to system.operatorPanel {
            doc /* Start and stop commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection temperatureControlledFluid connect system.fluidPath to patient {
            doc /* Temperature-controlled fluid */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
        connection mainsPower connect powerSupply to system.powerUnit {
            doc /* Mains power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection procedureRecord connect hospitalNetwork to system.controller {
            doc /* Procedure record */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection ambientHeat2 connect operatingRoom to system.thermalUnit {
            doc /* Ambient heat */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection replacementOfThePartsThatWear connect serviceTechnician to system.fluidPath {
            doc /* Replacement of the parts that wear */
            attribute kind : InterfaceKind = InterfaceKind::material;
        }
    }
}
