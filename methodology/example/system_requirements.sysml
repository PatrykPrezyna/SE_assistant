// What the system shall do, each traced to a stakeholder need. The activity
// Define system requirements reads and changes this file in place. Edits by
// hand are kept.
package SystemRequirements {
    private import RequirementDerivation::*;
    private import Stakeholders::*;
    private import StakeholderNeeds::*;

    requirement def SystemRequirement {
        doc /* An observable property of the system of interest, derived from a stakeholder need. */
        subject system : InfusionPump;
    }

    requirement <'REQ-1'> SetTemperatureInTheField : SystemRequirement {
        subject system : InfusionPump;
        doc /* When the surgeon chooses a target temperature, the InfusionPump shall store that temperature while the surgeon watches the surgical field. */
    }

    #derivation connection {
        end #original ::> SetTargetTemperature;
        end #derive ::> SetTemperatureInTheField;
    }

    requirement <'REQ-2'> HoldSetTemperature : SystemRequirement {
        subject system : InfusionPump;
        doc /* While a procedure is underway, the InfusionPump shall keep the delivered temperature equal to the set value. */
    }

    #derivation connection {
        end #original ::> StableTemperature;
        end #derive ::> HoldSetTemperature;
    }

    requirement <'REQ-5'> KeepTissueTemperatureSafe : SystemRequirement {
        subject system : InfusionPump;
        doc /* While a procedure is underway, the InfusionPump shall keep the treated tissue at a safe temperature. */
    }

    #derivation connection {
        end #original ::> SafeTissueTemperature;
        end #derive ::> KeepTissueTemperatureSafe;
    }

    requirement <'REQ-3'> ShowDerivedNeed : SystemRequirement {
        subject system : InfusionPump;
        doc /* The InfusionPump shall record the stakeholder need each of its requirements comes from. */
    }

    #derivation connection {
        end #original ::> TraceableNeeds;
        end #derive ::> ShowDerivedNeed;
    }

    requirement <'REQ-4'> KeepConformityEvidence : SystemRequirement {
        subject system : InfusionPump;
        doc /* Where a requirement applies, the InfusionPump shall hold evidence that the requirement is met. */
    }

    #derivation connection {
        end #original ::> ShownConformity;
        end #derive ::> KeepConformityEvidence;
    }

    requirement <'REQ-6'> StopOnCommand : SystemRequirement {
        subject system : InfusionPump;
        doc /* When the nurse commands a stop, the InfusionPump shall stop the flow. */
    }

    #derivation connection {
        end #original ::> StopWithoutDelay;
        end #derive ::> StopOnCommand;
    }

    comment DeferredNeed7 about ReachWearParts /* Deferred: Access for maintenance is settled with the mechanical design. */
}
