// Generated from process/context.yaml by context_diagram.py. Edit the register and run the tool again. Hand edits to this file are overwritten.
// SystemContext is the boundary. OperationalContext, written by
// stakeholder analysis, lists who has a stake. A part def that
// already exists is reused here and is not defined again.
package Context {
    private import NewProject::*;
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

    part def PowerSupply :> ExternalSystem {
        doc /* Provides electrical power (in). */
    }

    part def Internet :> ExternalSystem {
        doc /* Enables communication with AI assistant and remote support (both). */
    }

    part def KitchenTable :> Environment {
        doc /* Provides stable surface for operation (in). */
    }

    part def SystemContext {
        doc /* Automatically bake fresh bread on a schedule, store ingredients for five loaves, offer bread varieties, and slice fresh bread. The system of interest and the people, systems, and places that interact with it. OperationalContext lists who has a stake, including roles that do not cross this boundary. */
        part system : SmartBreadMaker;
        part busyParent : BusyParent;
        part personalAIAssistant : PersonalAIAssistant;
        part housekeeper : Housekeeper;
        part supportOrganization : SupportOrganization;
        part powerSupply : PowerSupply;
        part internet : Internet;
        part kitchenTable : KitchenTable;

        connection setsBakingScheduleReceivesFreshBreadAndSlicedBread connect busyParent to system {
            doc /* Sets baking schedule, receives fresh bread and sliced bread (both). */
        }
        connection readsIngredientLevelsReceivesUsageDataSendsIngredientOrders connect personalAIAssistant to system {
            doc /* Reads ingredient levels, receives usage data, sends ingredient orders (both). */
        }
        connection deliversAndRefillsIngredientStorage connect housekeeper to system {
            doc /* Delivers and refills ingredient storage (in). */
        }
        connection troubleshootsIssuesAndPerformsRepairs connect supportOrganization to system {
            doc /* Troubleshoots issues and performs repairs (both). */
        }
        connection providesElectricalPower connect powerSupply to system {
            doc /* Provides electrical power (in). */
        }
        connection enablesCommunicationWithAIAssistantAndRemoteSupport connect internet to system {
            doc /* Enables communication with AI assistant and remote support (both). */
        }
        connection providesStableSurfaceForOperation connect kitchenTable to system {
            doc /* Provides stable surface for operation (in). */
        }
    }
}
