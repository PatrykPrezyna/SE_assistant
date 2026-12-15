package Scenarios {
    private import Context::*;
    private import StakeholderNeeds::*;
    private import Stakeholders::*;
    private import SystemRequirements::*;

    use case def DeliverInfusion {
        subject infusionPump : InfusionPump {
            perform 'Hold Temperature';
        }
        actor surgeon : Surgeon {
            perform 'Set Target Temperature';
        }
        actor nurse : Nurse {
            perform 'Start Infusion';
            perform 'Stop Infusion';
        }
        action 'Set Target Temperature';
        action 'Start Infusion';
        action 'Hold Temperature';
        action 'Stop Infusion';
        first start then 'Set Target Temperature';
        first 'Set Target Temperature' then 'Start Infusion';
        first 'Start Infusion' then 'Hold Temperature';
        first 'Hold Temperature' then 'Stop Infusion';
        first 'Stop Infusion' then done;
    }
}
