// Who has a stake in the system. The activity Identify stakeholders reads and
// changes this file in place. Edits by hand are kept.
package Stakeholders {
    private import Project::*;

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

    part def Homeowner :> Customer {
        doc /* Buys and lives with the system, wants lower electricity bills and backup power during outages. */
    }

    part def Installer :> Customer {
        doc /* Certified electrician who mounts, wires, and commissions the system. */
    }

    part def GridOperator :> RegulatoryStakeholder {
        doc /* Utility company that approves the grid connection and runs demand-response programs. */
    }

    part def ServiceTechnician :> Customer {
        doc /* Diagnoses faults and replaces battery modules during maintenance. */
    }

    part def ProductDevelopmentTeam :> InternalStakeholder {
        doc /* Designs and builds the product. */
    }

    part def CertificationBody :> RegulatoryStakeholder {
        doc /* Certifies safety compliance to UL 9540 and IEC 62619 standards. */
    }

    part def FireDepartmentAndBuildingInspector :> RegulatoryStakeholder {
        doc /* Approves the installation for fire safety and building code compliance. */
    }

    part def ContractManufacturer :> InternalStakeholder {
    }

    part def SolarDistributorAndReseller :> Customer {
    }

    part def Neighbors :> Customer {
    }

    part def OperationalContext {
        doc /* The system of interest and the stakeholders around it. */
        part homeBatteryStorageSystem : HomeBatteryStorageSystem;
        part homeowner : Homeowner;
        part installer : Installer;
        part gridOperator : GridOperator;
        part serviceTechnician : ServiceTechnician;
        part productDevelopmentTeam : ProductDevelopmentTeam;
        part certificationBody : CertificationBody;
        part fireDepartmentAndBuildingInspector : FireDepartmentAndBuildingInspector;
        part contractManufacturer : ContractManufacturer;
        part solarDistributorAndReseller : SolarDistributorAndReseller;
        part neighbors : Neighbors;
    }
}
