// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
    }

    requirement <'NEED-1'> ConvenientHealthyFood : StakeholderNeed {
        doc /* Good and healthy food without much work */
        stakeholder busyParent : BusyParent;
    }

    requirement <'NEED-2'> AffordablePrice : StakeholderNeed {
        doc /* Inexpensive */
        stakeholder busyParent : BusyParent;
    }

    requirement <'NEED-3'> ClearAPI : StakeholderNeed {
        doc /* Clear API to communicate with the SmartBreadMaker */
        stakeholder personalAIAssistant : PersonalAIAssistant;
    }

    requirement <'NEED-4'> EasyRefilling : StakeholderNeed {
        doc /* Easy and intuitive way to refill, knowing what to put where */
        stakeholder housekeeper : Housekeeper;
    }

    requirement <'NEED-5'> SafeRefilling : StakeholderNeed {
        doc /* Safety—not to clump their fingers */
        stakeholder housekeeper : Housekeeper;
    }

    requirement <'NEED-6'> QuickRefilling : StakeholderNeed {
        doc /* Speed—they have a lot to do in the house */
        stakeholder housekeeper : Housekeeper;
    }

    requirement <'NEED-7'> QuietOperation : StakeholderNeed {
        doc /* Not noisy */
        stakeholder familyMembers : FamilyMembers;
    }

    requirement <'NEED-8'> DiagnosticInformation : StakeholderNeed {
        doc /* Self-diagnose information and steps to repair it */
        stakeholder supportOrganization : SupportOrganization;
    }

    requirement <'NEED-9'> WarrantyAndOperatingInfo : StakeholderNeed {
        doc /* Operating hours and warranty status */
        stakeholder supportOrganization : SupportOrganization;
    }
}
