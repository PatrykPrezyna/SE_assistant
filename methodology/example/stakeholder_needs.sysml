// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
        subject system : InfusionPump;
    }

    requirement <'NEED-1'> SetTargetTemperature : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The surgeon needs to set the target temperature without looking away from the surgical field. */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-2'> StableTemperature : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The surgeon needs the delivered temperature to stay at the set value for the whole procedure. */
        stakeholder surgeon : Surgeon;
    }

    requirement <'NEED-6'> StopWithoutDelay : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The nurse needs to stop the infusion at once when the surgeon asks for it. */
        stakeholder nurse : Nurse;
    }

    requirement <'NEED-5'> SafeTissueTemperature : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The patient needs the treated tissue to stay at a safe temperature for the whole procedure. */
        stakeholder patient : Patient;
    }

    requirement <'NEED-3'> TraceableNeeds : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The systems engineer needs every later requirement to trace to a stakeholder need. */
        stakeholder systemsEngineer : SystemsEngineer;
    }

    requirement <'NEED-4'> ShownConformity : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The notified body needs each applicable requirement to have traceable evidence of conformity. */
        stakeholder notifiedBody : NotifiedBody;
    }

    requirement <'NEED-7'> ReachWearParts : StakeholderNeed {
        subject system : InfusionPump;
        doc /* The service technician needs to reach the parts that wear without taking the pump apart. */
        stakeholder serviceTechnician : ServiceTechnician;
    }
}
