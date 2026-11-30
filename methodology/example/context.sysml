// Generated from process/context.yaml by context_diagram.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// SystemContext is the boundary. OperationalContext, written by
// stakeholder analysis, lists who has a stake. A part def that
// already exists is reused here and is not defined again.
package Context {
    private import Stakeholders::*;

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

    part def Nurse :> Person {
        doc /* starts and stops the pump (both). */
    }

    part def PowerSupply :> ExternalSystem {
        doc /* supplies power (in). */
    }

    part def HospitalNetwork :> ExternalSystem {
        doc /* exchanges the procedure record with the EHR (both). */
    }

    part def OperatingRoom :> Environment {
        doc /* ambient heat (in). */
    }

    part def ServiceTechnician :> Person {
        doc /* maintains the pump (both). */
    }

    part def SystemContext {
        doc /* Delivers temperature-controlled fluid to a patient during a procedure. The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : InfusionPump;
        part surgeon : Surgeon;
        part patient : Patient;
        part nurse : Nurse;
        part powerSupply : PowerSupply;
        part hospitalNetwork : HospitalNetwork;
        part operatingRoom : OperatingRoom;
        part serviceTechnician : ServiceTechnician;

        connection setsTemperature connect surgeon to system {
            doc /* sets temperature (in). */
        }
        connection receivesTheInfusion connect system to patient {
            doc /* receives the infusion (out). */
        }
        connection startsAndStopsThePump connect nurse to system {
            doc /* starts and stops the pump (both). */
        }
        connection suppliesPower connect powerSupply to system {
            doc /* supplies power (in). */
        }
        connection exchangesTheProcedureRecordWithTheEHR connect hospitalNetwork to system {
            doc /* exchanges the procedure record with the EHR (both). */
        }
        connection ambientHeat connect operatingRoom to system {
            doc /* ambient heat (in). */
        }
        connection maintainsThePump connect serviceTechnician to system {
            doc /* maintains the pump (both). */
        }
    }
}
