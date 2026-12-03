package Scenarios {
    part def Patryk;

    private import Context::*;
    private import StakeholderNeeds::*;
    private import Stakeholders::*;
    private import SystemRequirements::*;

    use case def DeliverInfusion {
        actor nurse : Nurse {
            perform 'Stop Infusion';
            perform 'Set Target Temperature';
        }
        actor infusionPump : InfusionPump {
            perform 'Hold Temperature';
            perform 'Start Infusion';
        }
        actor surgeon : Surgeon;
        actor patryk : Patryk {
            perform Test;
        }
        action 'Set Target Temperature' {
            out item TargetTemperature;
        }
        action 'Start Infusion';
        action 'Hold Temperature' {
            in item TargetTemperature;
        }
        action 'Stop Infusion';
        action Test;
        first start then 'Set Target Temperature';
        first 'Set Target Temperature' then 'Start Infusion';
        first 'Start Infusion' then 'Hold Temperature';
        first 'Hold Temperature' then 'Stop Infusion';
        first 'Stop Infusion' then Test;
        first Test then done;
        flow 'Set Target Temperature'.TargetTemperature to 'Hold Temperature'.TargetTemperature;
    }
}
