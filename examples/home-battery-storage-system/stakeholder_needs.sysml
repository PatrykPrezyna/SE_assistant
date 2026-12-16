// What each stakeholder needs. The activity Define stakeholder needs reads and
// changes this file in place. Edits by hand are kept.
package StakeholderNeeds {
    private import Project::*;
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
        subject system : HomeBatteryStorageSystem;
    }

    requirement <'NEED-1'> CoverEveningConsumption : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The system shall cover most of the evening household consumption from stored solar energy. */
        stakeholder homeowner : Homeowner;
    }

    requirement <'NEED-2'> SeamlessOutageBackup : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* Critical loads shall stay powered during a grid outage without the homeowner noticing the switch. */
        stakeholder homeowner : Homeowner;
    }

    requirement <'NEED-3'> MonitorEnergyOnPhone : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The homeowner shall see energy flows, savings and backup time on the phone. */
        stakeholder homeowner : Homeowner;
    }

    requirement <'NEED-4'> SafeWithNoFireRisk : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The system shall be safe in the home with no fire risk. */
        stakeholder homeowner : Homeowner;
    }

    requirement <'NEED-5'> LongServiceLife : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The system shall have a long service life of at least 10 years with a warranty. */
        stakeholder homeowner : Homeowner;
    }

    requirement <'NEED-6'> QuickInstallation : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* One installer shall install and commission the system in under 4 hours. */
        stakeholder installer : Installer;
    }

    requirement <'NEED-7'> ConfigureWithApp : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The installer shall configure the system with the mobile app without a laptop. */
        stakeholder installer : Installer;
    }

    requirement <'NEED-8'> FollowGridCodesAndDR : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The system shall follow grid codes (IEEE 1547 / VDE-AR-N 4105) and respond to demand-response dispatch. */
        stakeholder gridOperator : GridOperator;
    }

    requirement <'NEED-9'> RemoteDiagnosisAndModuleReplacement : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The service technician shall diagnose faults remotely and replace a battery module in under 1 hour. */
        stakeholder serviceTechnician : ServiceTechnician;
    }

    requirement <'NEED-10'> ComplianceEvidence : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The certification body needs evidence of compliance with UL 9540 and IEC 62619. */
        stakeholder certificationBody : CertificationBody;
    }

    requirement <'NEED-11'> EmergencyShutdownAndThermalContainment : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The system shall have a clearly labeled emergency shutdown and thermal runaway containment. */
        stakeholder fireDepartmentAndBuildingInspector : FireDepartmentAndBuildingInspector;
    }

    requirement <'NEED-14'> ModularSKUForInventoryEfficiency : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall offer one base SKU that covers 10 to 20 kWh usable capacity with add-on modules, so the distributor and reseller can keep inventory low. */
        stakeholder solarDistributorAndReseller : SolarDistributorAndReseller;
    }

    requirement <'NEED-12'> QuietOperation : StakeholderNeed {
        subject system : HomeBatteryStorageSystem;
        doc /* The system shall be quiet, below 35 dB(A) at 1 m. */
        stakeholder neighbors : Neighbors;
    }
}
