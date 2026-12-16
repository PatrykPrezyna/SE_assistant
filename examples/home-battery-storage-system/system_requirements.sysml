// What the system shall do, each traced to a stakeholder need. The activity
// Define system requirements reads and changes this file in place. Edits by
// hand are kept.
package SystemRequirements {
    private import RequirementDerivation::*;
    private import Project::*;
    private import Stakeholders::*;
    private import StakeholderNeeds::*;

    requirement def SystemRequirement {
        doc /* An observable property of the system of interest, derived from a stakeholder need. */
        subject system : HomeBatteryStorageSystem;
    }

    requirement <'REQ-1'> UsableEnergyCapacity : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall store a usable energy capacity of at least 10 kWh at 25 °C ambient temperature. */
    }

    #derivation connection {
        end #original ::> CoverEveningConsumption;
        end #derive ::> UsableEnergyCapacity;
    }

    requirement <'REQ-2'> ContinuousDischargepower : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall deliver continuous discharge power of at least 5 kW. */
    }

    #derivation connection {
        end #original ::> CoverEveningConsumption;
        end #derive ::> ContinuousDischargepower;
    }

    requirement <'REQ-3'> GridLossTransferTime : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* When grid voltage is lost, the HomeBatteryStorageSystem shall transfer to backup mode and supply critical loads within 20 milliseconds. */
    }

    #derivation connection {
        end #original ::> SeamlessOutageBackup;
        end #derive ::> GridLossTransferTime;
    }

    requirement <'REQ-4'> BackupContinuousPower : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall supply critical loads at 5 kW continuous power during backup mode. */
    }

    #derivation connection {
        end #original ::> SeamlessOutageBackup;
        end #derive ::> BackupContinuousPower;
    }

    requirement <'REQ-5'> BackupPeakPower : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall supply critical loads at 7.5 kW peak power for at least 10 seconds during backup mode. */
    }

    #derivation connection {
        end #original ::> SeamlessOutageBackup;
        end #derive ::> BackupPeakPower;
    }

    requirement <'REQ-6'> AppPowerFlowDisplay : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* While the system is operating, the app shall display power flows updated at least every 5 seconds. */
    }

    #derivation connection {
        end #original ::> MonitorEnergyOnPhone;
        end #derive ::> AppPowerFlowDisplay;
    }

    requirement <'REQ-7'> AppBackupTimeEstimate : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* While the system is operating, the app shall display the estimated backup time. */
    }

    #derivation connection {
        end #original ::> MonitorEnergyOnPhone;
        end #derive ::> AppBackupTimeEstimate;
    }

    requirement <'REQ-8'> ThermalRunawayContainment : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall contain thermal runaway in one battery cell such that it does not propagate to adjacent modules, per UL 9540A. */
    }

    #derivation connection {
        end #original ::> SafeWithNoFireRisk;
        end #derive ::> ThermalRunawayContainment;
    }

    requirement <'REQ-9'> CycleLife : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall retain at least 70% of its initial capacity after 6000 charge-discharge cycles. */
    }

    #derivation connection {
        end #original ::> LongServiceLife;
        end #derive ::> CycleLife;
    }

    requirement <'REQ-10'> CalendarLife : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall maintain usable capacity for a calendar life of at least 10 years. */
    }

    #derivation connection {
        end #original ::> LongServiceLife;
        end #derive ::> CalendarLife;
    }

    requirement <'REQ-11'> InstallationWeight : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* Each wall-mounted piece of the HomeBatteryStorageSystem shall weigh no more than 30 kg. */
    }

    #derivation connection {
        end #original ::> QuickInstallation;
        end #derive ::> InstallationWeight;
    }

    requirement <'REQ-12'> CommissioningTime : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall be commissioned via the mobile app in 30 minutes or less. */
    }

    #derivation connection {
        end #original ::> QuickInstallation;
        end #derive ::> CommissioningTime;
    }

    requirement <'REQ-13'> AppCommissioningParameters : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* Where commissioning is performed, all parameters shall be settable over Bluetooth or Wi-Fi from the app. */
    }

    #derivation connection {
        end #original ::> ConfigureWithApp;
        end #derive ::> AppCommissioningParameters;
    }

    requirement <'REQ-14'> GridCodeCompliance : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall comply with IEEE 1547-2018 and VDE-AR-N 4105 grid connection standards. */
    }

    #derivation connection {
        end #original ::> FollowGridCodesAndDR;
        end #derive ::> GridCodeCompliance;
    }

    requirement <'REQ-15'> DemandResponseDispatchResponse : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* When a demand-response dispatch is received, the system shall respond within 2 seconds. */
    }

    #derivation connection {
        end #original ::> FollowGridCodesAndDR;
        end #derive ::> DemandResponseDispatchResponse;
    }

    requirement <'REQ-16'> RemoteDiagnostics : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall report fault codes to the cloud within 60 seconds of detection. */
    }

    #derivation connection {
        end #original ::> RemoteDiagnosisAndModuleReplacement;
        end #derive ::> RemoteDiagnostics;
    }

    requirement <'REQ-17'> ModuleReplacementTime : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* A battery module of the HomeBatteryStorageSystem shall be replaceable with standard tools in 1 hour or less. */
    }

    #derivation connection {
        end #original ::> RemoteDiagnosisAndModuleReplacement;
        end #derive ::> ModuleReplacementTime;
    }

    requirement <'REQ-18'> UL9540Certification : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall be certified to UL 9540. */
    }

    #derivation connection {
        end #original ::> ComplianceEvidence;
        end #derive ::> UL9540Certification;
    }

    requirement <'REQ-19'> IEC62619Certification : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall be certified to IEC 62619. */
    }

    #derivation connection {
        end #original ::> ComplianceEvidence;
        end #derive ::> IEC62619Certification;
    }

    requirement <'REQ-20'> EmergencyShutdownSwitch : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall have an external emergency stop switch that disconnects all DC and AC power within 1 second. */
    }

    #derivation connection {
        end #original ::> EmergencyShutdownAndThermalContainment;
        end #derive ::> EmergencyShutdownSwitch;
    }

    requirement <'REQ-21'> NoiseLevel : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall produce noise no greater than 35 dB(A) at 1 meter distance at full power output. */
    }

    #derivation connection {
        end #original ::> QuietOperation;
        end #derive ::> NoiseLevel;
    }

    requirement <'REQ-22'> ModularCapacityExtension : SystemRequirement {
        subject system : HomeBatteryStorageSystem;
        doc /* The HomeBatteryStorageSystem shall be extendable from 10 kWh to 20 kWh usable capacity by adding up to four battery modules without replacing the inverter. */
    }

    #derivation connection {
        end #original ::> ModularSKUForInventoryEfficiency;
        end #derive ::> ModularCapacityExtension;
    }
}
