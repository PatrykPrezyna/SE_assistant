// What is outside the system and interacts with it. The activity Define the
// system context reads and changes this file in place. Edits by hand are kept.
// SystemContext is the boundary. OperationalContext lists who has a stake.
package Context {
    private import Stakeholders::*;

    enum def FlowDirection {
        doc /* Which way an interaction crosses the boundary of the system. */
        enum intoSystem;
        enum outOfSystem;
        enum bothWays;
    }

    abstract part def ExternalEntity {
        doc /* Something outside the system of interest that interacts with it. */
    }

    abstract part def Person :> ExternalEntity {
        doc /* A person or role outside the system of interest. */
    }

    abstract part def ExternalSystem :> ExternalEntity {
        doc /* A device, software system, or utility outside the system of interest. */
    }

    abstract part def Environment :> ExternalEntity {
        doc /* A place or surroundings the system is used, stored, or transported in. */
    }

    part def PowerSupply :> ExternalSystem {
    }

    part def HospitalNetwork :> ExternalSystem {
    }

    part def OperatingRoom :> Environment {
    }

    part def SystemContext {
        doc Purpose /* Delivers temperature-controlled fluid to a patient during a procedure. */
        doc /* The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : InfusionPump;
        part surgeon : Surgeon, Person;
        part patient : Patient, Person;
        part nurse : Nurse, Person;
        part powerSupply : PowerSupply;
        part hospitalNetwork : HospitalNetwork;
        part operatingRoom : OperatingRoom;
        part serviceTechnician : ServiceTechnician, Person;

        connection setsTemperature connect surgeon to system {
            doc /* sets temperature */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection receivesTheInfusion connect system to patient {
            doc /* receives the infusion */
            attribute direction : FlowDirection = FlowDirection::outOfSystem;
        }
        connection startsAndStopsThePump connect nurse to system {
            doc /* starts and stops the pump */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection suppliesPower connect powerSupply to system {
            doc /* supplies power */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection exchangesTheProcedureRecordWithTheEHR connect hospitalNetwork to system {
            doc /* exchanges the procedure record with the EHR */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
        connection ambientHeat connect operatingRoom to system {
            doc /* ambient heat */
            attribute direction : FlowDirection = FlowDirection::intoSystem;
        }
        connection maintainsThePump connect serviceTechnician to system {
            doc /* maintains the pump */
            attribute direction : FlowDirection = FlowDirection::bothWays;
        }
    }
}
