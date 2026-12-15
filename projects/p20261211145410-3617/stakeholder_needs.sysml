// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package StakeholderNeeds {
    private import NewProject::*;
    private import Stakeholders::*;

    requirement def StakeholderNeed {
        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */
        subject system : SmartBreadMaker;
    }

    requirement <'NEED-1'> ConvenientHealthyFood : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Good and healthy food without much work */
        stakeholder busyParent : BusyParent;
    }

    requirement <'NEED-2'> AffordablePrice : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Inexpensive */
        stakeholder busyParent : BusyParent;
    }

    requirement <'NEED-3'> ClearAPI : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Clear API to communicate with the SmartBreadMaker */
        stakeholder personalAIAssistant : PersonalAIAssistant;
    }

    requirement <'NEED-4'> EasyRefilling : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Easy and intuitive way to refill, knowing what to put where */
        stakeholder housekeeper : Housekeeper;
    }

    requirement <'NEED-5'> SafeRefilling : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Safety—not to clump their fingers */
        stakeholder housekeeper : Housekeeper;
    }

    requirement <'NEED-6'> QuickRefilling : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Speed—they have a lot to do in the house */
        stakeholder housekeeper : Housekeeper;
    }

    requirement <'NEED-7'> QuietOperation : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Not noisy */
        stakeholder familyMembers : FamilyMembers;
    }

    requirement <'NEED-8'> DiagnosticInformation : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Self-diagnose information and steps to repair it */
        stakeholder supportOrganization : SupportOrganization;
    }

    requirement <'NEED-9'> WarrantyAndOperatingInfo : StakeholderNeed {
        subject system : SmartBreadMaker;
        doc /* Operating hours and warranty status */
        stakeholder supportOrganization : SupportOrganization;
    }
}
