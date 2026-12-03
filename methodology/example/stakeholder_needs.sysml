// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
    }

    requirement <'NEED-1'> SetTargetTemperature : StakeholderNeed {
        doc /* The surgeon needs to set the target temperature for the infusion. Stakeholder: Surgeon (Customer). */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-2'> StableTemperature : StakeholderNeed {
        doc /* The surgeon needs the temperature to remain stable during the procedure. Stakeholder: Surgeon (Customer). */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-6'> StopWithoutDelay : StakeholderNeed {
        doc /* The nurse needs to stop the infusion immediately when commanded. Stakeholder: Nurse (Customer). */
        stakeholder nurse : Nurse;
    }

    requirement <'NEED-5'> SafeTissueTemperature : StakeholderNeed {
        doc /* The patient needs the infused fluid to be at a safe temperature to avoid tissue damage. Stakeholder: Patient (Customer). */
        stakeholder patient : Patient;
    }

    requirement <'NEED-7'> ReachWearParts : StakeholderNeed {
        doc /* The service technician needs to access wear parts for replacement. Stakeholder: ServiceTechnician (Other). */
        stakeholder serviceTechnician : ServiceTechnician;
    }
}
