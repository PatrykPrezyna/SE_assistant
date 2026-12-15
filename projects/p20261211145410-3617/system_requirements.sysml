// Generated from process/system_requirements.yaml by system_requirements.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
package SystemRequirements {
    private import RequirementDerivation::*;
    private import NewProject::*;
    private import Stakeholders::*;
    private import StakeholderNeeds::*;

    requirement def SystemRequirement {
        doc /* An observable property of the system of interest, derived from a stakeholder need. */
        subject system : SmartBreadMaker;
    }

    requirement <'REQ-1'> AutomaticOperation : SystemRequirement {
        subject system : SmartBreadMaker;
        doc /* The SmartBreadMaker shall require no more than 5 minutes of user interaction per loaf. */
    }

    #derivation connection {
        end #original ::> ConvenientHealthyFood;
        end #derive ::> AutomaticOperation;
    }

    requirement <'REQ-2'> NoSugarRecipes : SystemRequirement {
        subject system : SmartBreadMaker;
        doc /* The SmartBreadMaker shall not use sugar in any bread recipe. */
    }

    #derivation connection {
        end #original ::> ConvenientHealthyFood;
        end #derive ::> NoSugarRecipes;
    }
}
