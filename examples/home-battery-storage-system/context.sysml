// What is outside the system and interacts with it. The activity Define the
// system context reads and changes this file in place. Edits by hand are kept.
// SystemContext is the boundary. OperationalContext lists who has a stake.
package Context {
    private import Project::*;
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

    part def UtilityGrid :> ExternalSystem;

    part def RooftopPVArray :> ExternalSystem;

    part def HomeElectricalPanel :> ExternalSystem {
        doc /* Household loads and critical loads */
    }

    part def MobileAppAndCloudService :> ExternalSystem;

    part def UtilityDemandResponseServer :> ExternalSystem;

    part def SmartEnergyMeter :> ExternalSystem;

    part def InstallationEnvironment :> Environment {
        doc /* Garage or utility room with ambient temperature -20 to 50°C, humidity, dust */
    }

    part def WeatherForecastService :> ExternalSystem;

    part def SystemContext {
        doc Purpose /* Store surplus solar energy and power the home during evening, night, and outages; participate in demand-response programs. */
        doc /* The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : HomeBatteryStorageSystem;
        part homeowner : Homeowner, Person;
        part installer : Installer, Person;
        part serviceTechnician : ServiceTechnician, Person;
        part fireDepartmentAndBuildingInspector : FireDepartmentAndBuildingInspector, Person;
        part gridOperator : GridOperator, ExternalSystem;
        part utilityGrid : UtilityGrid;
        part rooftopPVArray : RooftopPVArray;
        part homeElectricalPanel : HomeElectricalPanel;
        part mobileAppAndCloudService : MobileAppAndCloudService;
        part utilityDemandResponseServer : UtilityDemandResponseServer;
        part smartEnergyMeter : SmartEnergyMeter;
        part installationEnvironment : InstallationEnvironment;
        part weatherForecastService : WeatherForecastService;

        connection viewsSystemStatusAndSetsOperatingModesThroughMobileApp connect homeowner to system {
            doc /* Views system status and sets operating modes through mobile app */
        }
        connection mountsWiresAndCommissionsTheSystem connect installer to system {
            doc /* Mounts, wires, and commissions the system */
        }
        connection diagnosesFaultsAndReplacesBatteryModules connect serviceTechnician to system {
            doc /* Diagnoses faults and replaces battery modules */
        }
        connection inspectsTheInstallationForFireSafetyAndCodeCompliance connect fireDepartmentAndBuildingInspector to system {
            doc /* Inspects the installation for fire safety and code compliance */
        }
        connection sendsDemandResponseDispatchSignalsReceivesPerformanceReports connect gridOperator to system {
            doc /* Sends demand-response dispatch signals; receives performance reports */
        }
        connection exchangesACPowerImportWhenChargingExportWhenDischarging connect utilityGrid to system {
            doc /* Exchanges AC power (import when charging, export when discharging) */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection suppliesDCSolarPowerToChargeTheBattery connect rooftopPVArray to system {
            doc /* Supplies DC solar power to charge the battery */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection receivesACPowerFromTheSystem connect system to homeElectricalPanel {
            doc /* Receives AC power from the system */
            attribute direction : FlowDirection = FlowDirection::outOfSystem;
        }
        connection receivesTelemetryDataSendsUserSettingsAndFirmwareUpdatesOverWiFi connect mobileAppAndCloudService to system {
            doc /* Receives telemetry data; sends user settings and firmware updates over Wi-Fi */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection sendsDRDispatchSignalsReceivesPerformanceReports connect utilityDemandResponseServer to system {
            doc /* Sends DR dispatch signals; receives performance reports */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection providesGridImportExportMeasurementsOverModbus connect smartEnergyMeter to system {
            doc /* Provides grid import/export measurements over Modbus */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection systemRejectsHeatToTheEnvironment connect installationEnvironment to system {
            doc /* System rejects heat to the environment */
        }
        connection providesASolarProductionForecastForChargeScheduling connect weatherForecastService to system {
            doc /* Provides a solar production forecast for charge scheduling */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
    }
}
