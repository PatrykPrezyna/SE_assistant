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

    part def CleaningPersonnel :> Customer {
        doc /* Primary operator of the system; directly affected by cleaning efficiency, ease of use, and maintenance requirements. Their feedback drives product improvements. Relation: Affected by the system. */
        attribute interacts : Boolean = true;
    }

    part def Teacher :> Customer {
        doc /* Classroom occupant affected by cleaning quality, noise levels, and safety. Provides feedback on classroom environment and toy detection accuracy. Relation: Affected by the system. */
        attribute interacts : Boolean = true;
    }

    part def ShoolDirectors :> Customer {
        doc /* Facility manager who makes purchasing and operational decisions. Balances budget constraints with safety compliance and teacher satisfaction. Relation: Able to influence the system. */
        attribute interacts : Boolean = false;
    }

    part def FacilityTechnician :> Customer {
        doc /* Responsible for routine maintenance, troubleshooting, system diagnostics, and coordination between cleaning personnel and service teams. Requires intuitive interfaces, clear maintenance procedures, and remote support capabilities. Relation: Affected by the system. */
        attribute interacts : Boolean = true;
    }

    part def Parent :> Customer {
        doc /* Relation: Affected by the system. */
        attribute interacts : Boolean = false;
    }

    part def ProductSafetyAuthority :> RegulatoryStakeholder {
        doc /* Market surveillance authority that checks electrical appliances against the product safety rules and can stop the sale of a product that does not meet them. Relation: Able to influence the system. */
        attribute interacts : Boolean = false;
    }

    part def ServiceTeam :> InternalStakeholder {
        doc /* Provides technical support, repairs, and remote diagnostics. Requires comprehensive documentation and remote troubleshooting capabilities. Relation: Supports a life cycle stage. */
        attribute interacts : Boolean = true;
    }

    part def ProductManager :> InternalStakeholder {
        doc /* Defines product strategy, market positioning, and feature prioritization based on stakeholder feedback and competitive analysis. Relation: Able to influence the system. */
        attribute interacts : Boolean = false;
    }

    part def MechanicalEngineer :> InternalStakeholder {
        doc /* Designs and validates mechanical subsystems (cleaning mechanism, navigation, sensors) to meet performance and reliability requirements. Relation: Supports a life cycle stage. */
        attribute interacts : Boolean = false;
    }

    part def SoftwareEngineer :> InternalStakeholder {
        doc /* Develops control algorithms, detection systems, and remote support interfaces to enable autonomous operation and diagnostics. Relation: Supports a life cycle stage. */
        attribute interacts : Boolean = false;
    }

    part def DayCareVacuumCleaner {
        doc /* System of interest named in the stakeholder register. Later activities add its structure. */
    }

    part def OperationalContext {
        doc /* The system of interest and the stakeholders around it. */
        part dayCareVacuumCleaner : DayCareVacuumCleaner;
        part cleaningPersonnel : CleaningPersonnel;
        part teacher : Teacher;
        part shoolDirectors : ShoolDirectors;
        part facilityTechnician : FacilityTechnician;
        part parent : Parent;
        part productSafetyAuthority : ProductSafetyAuthority;
        part serviceTeam : ServiceTeam;
        part productManager : ProductManager;
        part mechanicalEngineer : MechanicalEngineer;
        part softwareEngineer : SoftwareEngineer;
    }
}
