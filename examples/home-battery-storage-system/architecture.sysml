// The parts of the system and what they exchange. The activities Decompose
// the system and Define the interfaces read and change this file in place.
// Edits by hand are kept.
package Architecture {
    private import Project::*;
    private import SystemRequirements::*;
    private import Context::*;

    enum def InterfaceKind {
        doc /* What passes through an interface. */
        enum material;
        enum energy;
        enum signal;
        enum mechanical;
    }

    part def BatteryModuleStack {
        doc /* LFP cells in 2.5 kWh modules, 4 modules stacked in series for 10 kWh usable capacity */
        satisfy 'REQ-1';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
        satisfy 'REQ-22';
    }

    part def BatteryManagementSystem {
        doc /* Monitors individual cells, performs balancing, enforces protection limits, and detects thermal runaway. */
        satisfy 'REQ-8';
        satisfy 'REQ-9';
        satisfy 'REQ-10';
    }

    part def HybridInverterPowerConversionUnit {
        doc /* Bidirectional DC/AC conversion, MPPT for PV input, supplies AC power to home and grid. */
        satisfy 'REQ-1';
        satisfy 'REQ-2';
        satisfy 'REQ-4';
        satisfy 'REQ-5';
        satisfy 'REQ-14';
        satisfy 'REQ-15';
    }

    part def GridInterfaceAndBackupSwitch {
        doc /* Anti-islanding relay, automatic transfer switch for grid loss detection, emergency stop disconnect. */
        satisfy 'REQ-2';
        satisfy 'REQ-3';
        satisfy 'REQ-14';
        satisfy 'REQ-20';
    }

    part def EnergyManagementController {
        doc /* Control logic, scheduling, demand-response event handling, state-of-charge management. */
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-13';
        satisfy 'REQ-14';
        satisfy 'REQ-15';
        satisfy 'REQ-16';
    }

    part def CommunicationGateway {
        doc /* Wi-Fi, Bluetooth, and Modbus interfaces for app communication, cloud telemetry, and smart meter integration. */
        satisfy 'REQ-6';
        satisfy 'REQ-7';
        satisfy 'REQ-13';
        satisfy 'REQ-16';
        satisfy 'REQ-17';
    }

    part def ThermalManagementSystem {
        doc /* Heat sinks, fan, and cell heaters to maintain optimal battery temperature and reject system heat. */
        satisfy 'REQ-5';
        satisfy 'REQ-21';
    }

    part def EnclosureAndMounting {
        doc /* IP55 wall-mount housing with fire barrier between modules */
        satisfy 'REQ-11';
        satisfy 'REQ-12';
        satisfy 'REQ-18';
        satisfy 'REQ-19';
        satisfy 'REQ-20';
        satisfy 'REQ-22';
    }

    part def HomeBatteryStorageSystemArchitecture :> HomeBatteryStorageSystem {
        doc /* The subsystems of HomeBatteryStorageSystem and the interfaces between its parts. */
        part batteryModuleStack : BatteryModuleStack;
        part batteryManagementSystem : BatteryManagementSystem;
        part hybridInverterPowerConversionUnit : HybridInverterPowerConversionUnit;
        part gridInterfaceAndBackupSwitch : GridInterfaceAndBackupSwitch;
        part energyManagementController : EnergyManagementController;
        part communicationGateway : CommunicationGateway;
        part thermalManagementSystem : ThermalManagementSystem;
        part enclosureAndMounting : EnclosureAndMounting;

        connection cellVoltagesAndTemperatures connect batteryModuleStack to batteryManagementSystem {
            doc /* cell voltages and temperatures */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection dcPowerVBus connect batteryModuleStack to hybridInverterPowerConversionUnit {
            doc /* DC power 48-400 V bus */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection socLimitsAndAlarmsOverCAN connect batteryManagementSystem to energyManagementController {
            doc /* SoC, limits and alarms over CAN */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection acPowerV connect hybridInverterPowerConversionUnit to gridInterfaceAndBackupSwitch {
            doc /* AC power 230/240 V */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection powerSetpointsAndModeCommands connect energyManagementController to hybridInverterPowerConversionUnit {
            doc /* power setpoints and mode commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection telemetryAndCommands connect energyManagementController to communicationGateway {
            doc /* telemetry and commands */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection relayOpenCloseCommandsAndGridStatus connect energyManagementController to gridInterfaceAndBackupSwitch {
            doc /* relay open/close commands and grid status */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection heatRemovalAndCellHeating connect thermalManagementSystem to batteryModuleStack {
            doc /* heat removal and cell heating */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection heatRemoval connect thermalManagementSystem to hybridInverterPowerConversionUnit {
            doc /* heat removal */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection mountingAndFireBarrier connect enclosureAndMounting to batteryModuleStack {
            doc /* mounting and fire barrier */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection mounting connect enclosureAndMounting to batteryManagementSystem {
            doc /* mounting */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection mounting2 connect enclosureAndMounting to hybridInverterPowerConversionUnit {
            doc /* mounting */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection mounting3 connect enclosureAndMounting to gridInterfaceAndBackupSwitch {
            doc /* mounting */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection mounting4 connect enclosureAndMounting to energyManagementController {
            doc /* mounting */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection mounting5 connect enclosureAndMounting to communicationGateway {
            doc /* mounting */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection mounting6 connect enclosureAndMounting to thermalManagementSystem {
            doc /* mounting */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
    }

    part def HomeBatteryStorageSystemInContext :> SystemContext {
        doc /* The system in its context: which part takes part in each interaction. */
        part :>> system : HomeBatteryStorageSystemArchitecture;

        connection dcSolarPower connect rooftopPVArray to system.hybridInverterPowerConversionUnit {
            doc /* DC solar power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection acGridPower connect utilityGrid to system.gridInterfaceAndBackupSwitch {
            doc /* AC grid power */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection acPowerToHouseholdAndCriticalLoads connect system.gridInterfaceAndBackupSwitch to homeElectricalPanel {
            doc /* AC power to household and critical loads */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection wiFiTelemetrySettingsFirmware connect system.communicationGateway to mobileAppAndCloudService {
            doc /* Wi-Fi telemetry, settings, firmware */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection drDispatchAndReports connect system.communicationGateway to utilityDemandResponseServer {
            doc /* DR dispatch and reports */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection modbusMeasurements connect system.communicationGateway to smartEnergyMeter {
            doc /* Modbus measurements */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection heatRejectionAndMechanicalWallMount connect system.enclosureAndMounting to installationEnvironment {
            doc /* heat rejection and mechanical wall mount */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection appStatusDisplayAndUserSettings connect system.communicationGateway to homeowner {
            doc /* app status display and user settings */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection wallMountAndCommissioningInterface connect system.enclosureAndMounting to installer {
            doc /* wall mount and commissioning interface */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection commissioningParametersViaApp connect system.energyManagementController to installer {
            doc /* commissioning parameters via app */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection remoteDiagnosticsAndFaultCodes connect system.communicationGateway to serviceTechnician {
            doc /* remote diagnostics and fault codes */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
        connection moduleReplacementAccess connect system.batteryModuleStack to serviceTechnician {
            doc /* module replacement access */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection emergencyStopFireBarrierAndSafetyLabels connect system.enclosureAndMounting to fireDepartmentAndBuildingInspector {
            doc /* emergency stop, fire barrier, and safety labels */
            attribute kind : InterfaceKind = InterfaceKind::mechanical;
        }
        connection gridConnectionAndAntiIslandingCompliance connect system.gridInterfaceAndBackupSwitch to gridOperator {
            doc /* grid connection and anti-islanding compliance */
            attribute kind : InterfaceKind = InterfaceKind::energy;
        }
        connection demandResponseDispatchHandling connect system.energyManagementController to gridOperator {
            doc /* demand-response dispatch handling */
            attribute kind : InterfaceKind = InterfaceKind::signal;
        }
    }
}
