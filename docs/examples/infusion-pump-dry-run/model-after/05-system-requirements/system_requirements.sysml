// Generated from process/system_requirements.yaml by system_requirements.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
package SystemRequirements {
    private import Stakeholders::*;
    private import StakeholderNeeds::*;

    requirement def SystemRequirement {
        doc /* An observable property of the system of interest, derived from a stakeholder need. */
        subject system : InfusionPump;
    }

    requirement <'REQ-1'> StoreTargetTemperature : SystemRequirement {
        subject system : InfusionPump;
        doc /* When the surgeon chooses a target temperature, the InfusionPump shall store that temperature. */
    }

    #derivation connection {
        end #original ::> SetTargetTemperature;
        end #derive ::> StoreTargetTemperature;
    }

    requirement <'REQ-2'> MaintainTemperatureAccuracy : SystemRequirement {
        subject system : InfusionPump;
        doc /* While a procedure is underway, the InfusionPump shall keep the delivered temperature within 1 degree Celsius of the set value. */
    }

    #derivation connection {
        end #original ::> StableTemperature;
        end #derive ::> MaintainTemperatureAccuracy;
    }

    requirement <'REQ-3'> StopFlowFast : SystemRequirement {
        subject system : InfusionPump;
        doc /* When the nurse commands a stop, the InfusionPump shall stop the flow within 2 seconds. */
    }

    #derivation connection {
        end #original ::> StopInfusionWithoutDelay;
        end #derive ::> StopFlowFast;
    }

    requirement <'REQ-4'> StopOnUnsafeTemperature : SystemRequirement {
        subject system : InfusionPump;
        doc /* If the fluid temperature leaves the safe range, then the InfusionPump shall stop the flow. */
    }

    #derivation connection {
        end #original ::> SafeFluidTemperature;
        end #derive ::> StopOnUnsafeTemperature;
    }

    requirement <'REQ-5'> RecordDeliveredTemperature : SystemRequirement {
        subject system : InfusionPump;
        doc /* The InfusionPump shall record the delivered temperature during each procedure. */
    }

    #derivation connection {
        end #original ::> SafetyEvidence;
        end #derive ::> RecordDeliveredTemperature;
    }
}
