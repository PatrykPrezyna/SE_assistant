// Who has a stake in the system. The activity Identify stakeholders reads and
// changes this file in place. Edits by hand are kept.
package Stakeholders {
    private import ScalarValues::*;

    enum def StakeRelation {
        doc /* How a stakeholder relates to the system. */
        enum affected { doc /* Affected by the system. */ }
        enum influences { doc /* Able to influence the system. */ }
        enum supports { doc /* Supports a life cycle stage. */ }
    }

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
        doc /* Primary operator of the system; directly affected by cleaning efficiency, ease of use, and maintenance requirements. Their feedback drives product improvements. */
        attribute relation : StakeRelation = StakeRelation::affected;
        attribute interacts : Boolean = true;
    }

    part def Teacher :> Customer {
        doc /* Classroom occupant affected by cleaning quality, noise levels, and safety. Provides feedback on classroom environment and toy detection accuracy. */
        attribute relation : StakeRelation = StakeRelation::affected;
        attribute interacts : Boolean = true;
    }

    part def FacilityTechnician :> Customer {
        doc /* Responsible for routine maintenance, troubleshooting, system diagnostics, and coordination between cleaning personnel and service teams. Requires intuitive interfaces, clear maintenance procedures, and remote support capabilities. */
        attribute relation : StakeRelation = StakeRelation::affected;
        attribute interacts : Boolean = true;
    }

    part def ProductSafetyAuthority :> RegulatoryStakeholder {
        doc /* Market surveillance authority that checks electrical appliances against the product safety rules and can stop the sale of a product that does not meet them. */
        attribute relation : StakeRelation = StakeRelation::influences;
        attribute interacts : Boolean = false;
    }

    part def ServiceTeam :> InternalStakeholder {
        doc /* Provides technical support, repairs, and remote diagnostics. Requires comprehensive documentation and remote troubleshooting capabilities. */
        attribute relation : StakeRelation = StakeRelation::supports;
        attribute interacts : Boolean = true;
    }

    part def ProductManager :> InternalStakeholder {
        doc /* Defines product strategy, market positioning, and feature prioritization based on stakeholder feedback and competitive analysis. */
        attribute relation : StakeRelation = StakeRelation::influences;
        attribute interacts : Boolean = false;
    }

    part def MechanicalEngineer :> InternalStakeholder {
        doc /* Designs and validates mechanical subsystems (cleaning mechanism, navigation, sensors) to meet performance and reliability requirements. */
        attribute relation : StakeRelation = StakeRelation::supports;
        attribute interacts : Boolean = false;
    }

    part def SoftwareEngineer :> InternalStakeholder {
        doc /* Develops control algorithms, detection systems, and remote support interfaces to enable autonomous operation and diagnostics. */
        attribute relation : StakeRelation = StakeRelation::supports;
        attribute interacts : Boolean = false;
    }

    part def SchoolDirector :> Customer {
        doc /* Day care director who makes purchasing and operational decisions. Balances budget constraints with safety compliance and teacher satisfaction. */
        attribute relation : StakeRelation = StakeRelation::influences;
        attribute interacts : Boolean = false;
    }

    part def DayCareVacuumCleaner {
        doc /* Autonomous robot vacuum cleaner for day care classrooms. It cleans the floor outside teaching hours, puts toys back on their shelves, reports hazards and defects to the staff, and can be diagnosed remotely. */
    }

    part def OperationalContext {
        doc /* The system of interest and the stakeholders around it. */
        part dayCareVacuumCleaner : DayCareVacuumCleaner;
        part cleaningPersonnel : CleaningPersonnel;
        part teacher : Teacher;
        part facilityTechnician : FacilityTechnician;
        part productSafetyAuthority : ProductSafetyAuthority;
        part serviceTeam : ServiceTeam;
        part productManager : ProductManager;
        part mechanicalEngineer : MechanicalEngineer;
        part softwareEngineer : SoftwareEngineer;
        part schoolDirector : SchoolDirector;
    }
}
