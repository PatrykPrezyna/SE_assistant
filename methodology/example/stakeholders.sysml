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

    abstract part def OtherStakeholder :> Stakeholder {
        doc /* A stakeholder in none of the other categories. */
    }

    part def Surgeon :> Customer {
        doc /* Uses the device on a patient during the procedure. */
        attribute relation : StakeRelation = StakeRelation::affected;
        attribute interacts : Boolean = true;
    }

    part def Nurse :> Customer {
        doc /* Starts and stops the pump during the procedure. */
        attribute relation : StakeRelation = StakeRelation::affected;
        attribute interacts : Boolean = true;
    }

    part def Patient :> Customer {
        doc /* The person the surgeon treats. The device acts on the patient during the procedure. */
        attribute relation : StakeRelation = StakeRelation::affected;
        attribute interacts : Boolean = true;
    }

    part def SystemsEngineer :> InternalStakeholder {
        doc /* Develops the product and keeps the model consistent with the design. */
        attribute relation : StakeRelation = StakeRelation::supports;
        attribute interacts : Boolean = false;
    }

    part def NotifiedBody :> RegulatoryStakeholder {
        doc /* Reviews the technical documentation before the device is placed on the market. */
        attribute relation : StakeRelation = StakeRelation::influences;
        attribute interacts : Boolean = false;
    }

    part def ServiceTechnician :> OtherStakeholder {
        doc /* Maintains the pump between procedures. */
        attribute relation : StakeRelation = StakeRelation::supports;
        attribute interacts : Boolean = true;
    }

    part def InfusionPump {
        doc /* The system of interest. Later activities add its structure. */
    }

    part def OperationalContext {
        doc /* The system of interest and the stakeholders around it. */
        part infusionPump : InfusionPump;
        part surgeon : Surgeon;
        part nurse : Nurse;
        part patient : Patient;
        part systemsEngineer : SystemsEngineer;
        part notifiedBody : NotifiedBody;
        part serviceTechnician : ServiceTechnician;
    }
}
