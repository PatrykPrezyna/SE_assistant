// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
    }

    requirement <'NEED-1'> SetTargetTemperature : StakeholderNeed {
        doc /* The surgeon needs to set the target temperature without looking away from the surgical field. Stakeholder: Surgeon (Customer). */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-2'> StableTemperature : StakeholderNeed {
        doc /* The surgeon needs the delivered temperature to stay at the set value for the whole procedure. Stakeholder: Surgeon (Customer). */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-6'> StopWithoutDelay : StakeholderNeed {
        doc /* The nurse needs to stop the infusion at once when the surgeon asks for it. Stakeholder: Nurse (Customer). */
        stakeholder nurse : Nurse;
    }

    requirement <'NEED-5'> SafeTissueTemperature : StakeholderNeed {
        doc /* The patient needs the treated tissue to stay at a safe temperature for the whole procedure. Stakeholder: Patient (Customer). */
        stakeholder patient : Patient;
    }

    requirement <'NEED-3'> TraceableNeeds : StakeholderNeed {
        doc /* The systems engineer needs every later requirement to trace to a stakeholder need. Stakeholder: SystemsEngineer (Internal stakeholder). */
        stakeholder systemsEngineer : SystemsEngineer;
    }

    requirement <'NEED-4'> ShownConformity : StakeholderNeed {
        doc /* The notified body needs each applicable requirement to have traceable evidence of conformity. Stakeholder: NotifiedBody (Regulatory). */
        stakeholder notifiedBody : NotifiedBody;
    }

    requirement <'NEED-7'> ReachWearParts : StakeholderNeed {
        doc /* The service technician needs to reach the parts that wear without taking the pump apart. Stakeholder: ServiceTechnician (Other). */
        stakeholder serviceTechnician : ServiceTechnician;
    }
}
