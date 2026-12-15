// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package Stakeholders {
    private import ScalarValues::*;
    private import NewProject::*;

    abstract part def Stakeholder {
        doc /* A role with a stake in the system of interest. */
    }

    abstract part def Customer :> Stakeholder {
        doc /* A person or organization who uses the product or is directly affected by it. */
    }

    abstract part def InternalStakeholder :> Stakeholder {
        doc /* A role inside the team that develops the product. */
    }

    abstract part def RegulatoryStakeholder :> Stakeholder {
        doc /* A body that decides whether the product may be placed on the market. */
    }

    part def BusyParent :> Customer {
        doc /* The busy family parent who uses the bread maker */
        attribute interacts : Boolean = true;
    }

    part def PersonalAIAssistant :> Stakeholder {
        doc /* Interacts with the customer to order ingredients */
        attribute interacts : Boolean = true;
    }

    part def Housekeeper :> Stakeholder {
        doc /* Refills the ingredient storage */
        attribute interacts : Boolean = true;
    }

    part def Joe :> InternalStakeholder {
        doc /* Electromechanical engineer, develops the product */
        attribute interacts : Boolean = false;
    }

    part def Matt :> InternalStakeholder {
        doc /* Software engineer, develops the product and verifies/validates */
        attribute interacts : Boolean = false;
    }

    part def FamilyMembers :> Stakeholder {
        doc /* Affected by noise from the bread maker */
        attribute interacts : Boolean = false;
    }

    part def SupportOrganization :> Stakeholder {
        doc /* Maintains and supports the bread maker after purchase */
        attribute interacts : Boolean = true;
    }

    part def OperationalContext {
        doc /* The system of interest and the stakeholders around it. */
        part smartBreadMaker : SmartBreadMaker;
        part busyParent : BusyParent;
        part personalAIAssistant : PersonalAIAssistant;
        part housekeeper : Housekeeper;
        part joe : Joe;
        part matt : Matt;
        part familyMembers : FamilyMembers;
        part supportOrganization : SupportOrganization;
    }
}
