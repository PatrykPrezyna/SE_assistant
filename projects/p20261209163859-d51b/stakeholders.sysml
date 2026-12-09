// Generated from process/stakeholders.yaml by stakeholder_analysis.py. Edit the register and run the tool again. Hand edits are overwritten.
package Stakeholders {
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

    part def Teacher :> Stakeholder {
        doc /* End user who operates the vacuum cleaner at the end of the day Category: not set. */
        attribute interacts : Boolean = true;
    }

    part def CleaningPersonnel :> Stakeholder {
        doc /* End user who operates the vacuum cleaner daily Category: not set. */
        attribute interacts : Boolean = true;
    }

    part def Director :> Stakeholder {
        doc /* Decides whether to buy or rent the vacuum cleaner for the day care center Category: not set. */
        attribute interacts : Boolean = false;
    }

    part def FacilityHausmeister :> Stakeholder {
        doc /* Maintains the vacuum cleaner, cleans it weekly, makes small repairs and changes wear parts Category: not set. */
        attribute interacts : Boolean = true;
    }

    part def ServiceTeam :> Stakeholder {
        doc /* Handles bigger repairs when the customer sends the device Category: not set. */
        attribute interacts : Boolean = true;
    }

    part def ProductManager :> InternalStakeholder {
        doc /* Internal stakeholder who handles product management, marketing, and sales Category: Internal stakeholder. */
        attribute interacts : Boolean = false;
    }

    part def MechanicalEngineer :> InternalStakeholder {
        doc /* Internal stakeholder who develops mechanical and electronic components Category: Internal stakeholder. */
        attribute interacts : Boolean = false;
    }

    part def SoftwareEngineer :> InternalStakeholder {
        doc /* Internal stakeholder who develops software Category: Internal stakeholder. */
        attribute interacts : Boolean = false;
    }

    part def DayCareVacuumCleaner {
        doc /* System of interest named in the stakeholder register. Later activities add its structure. */
    }

    part def OperationalContext {
        doc /* The system of interest and the stakeholders around it. */
        part dayCareVacuumCleaner : DayCareVacuumCleaner;
        part teacher : Teacher;
        part cleaningPersonnel : CleaningPersonnel;
        part director : Director;
        part facilityHausmeister : FacilityHausmeister;
        part serviceTeam : ServiceTeam;
        part productManager : ProductManager;
        part mechanicalEngineer : MechanicalEngineer;
        part softwareEngineer : SoftwareEngineer;
    }
}
