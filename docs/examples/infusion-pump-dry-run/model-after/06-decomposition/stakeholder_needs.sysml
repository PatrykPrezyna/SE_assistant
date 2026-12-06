// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
    }

    requirement <'NEED-1'> SetTargetTemperature : StakeholderNeed {
        doc /* The Surgeon needs to set the target temperature. Stakeholder: Surgeon (Customer). */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-2'> StableTemperature : StakeholderNeed {
        doc /* The Surgeon needs to trust that the temperature stays stable during the procedure. Stakeholder: Surgeon (Customer). */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-3'> StopInfusionWithoutDelay : StakeholderNeed {
        doc /* The Nurse needs to stop the infusion without delay. Stakeholder: Nurse (Customer). */
        stakeholder nurse : Nurse;
    }

    requirement <'NEED-4'> SafeFluidTemperature : StakeholderNeed {
        doc /* The Patient needs the fluid at a temperature that does not harm tissue. Stakeholder: Patient (Customer). */
        stakeholder patient : Patient;
    }

    requirement <'NEED-5'> AccessWearableParts : StakeholderNeed {
        doc /* The ServiceTechnician needs to reach the parts that wear, to replace them. Stakeholder: ServiceTechnician (not set). */
        stakeholder serviceTechnician : ServiceTechnician;
    }

    requirement <'NEED-6'> SafetyEvidence : StakeholderNeed {
        doc /* The Regulator needs evidence that the pump is safe before it goes on the market. Stakeholder: Regulator (Regulatory). */
        stakeholder regulator : Regulator;
    }
}
