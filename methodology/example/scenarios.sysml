package Scenarios {
    part def test1;

    part def Patryk;

    private import Context::*;
    private import StakeholderNeeds::*;
    private import Stakeholders::*;
    private import SystemRequirements::*;

    use case def DeliverInfusion {
        actor nurse : Nurse {
            perform 'Stop Infusion';
            perform 'Set Target Temperature';
            perform sterp1;
        }
        actor infusionPump : InfusionPump {
            perform 'Hold Temperature';
            perform 'test 3';
            perform test2;
        }
        actor surgeon : Surgeon {
            perform Test;
            perform step2;
        }
        actor patryk : Patryk;
        actor test1 : test1;
        action 'Set Target Temperature';
        action 'Hold Temperature';
        action 'Stop Infusion';
        action Test;
        action test2;
        action 'test 3';
        action sterp1;
        action step2;
        fork fork1;
        join join1;
        first start then 'Set Target Temperature';
        first Test then done;
        first 'Hold Temperature' then test2;
        first 'test 3' then Test;
        first test2 then 'Stop Infusion';
        first 'Stop Infusion' then fork1;
        first fork1 then sterp1;
        first sterp1 then join1;
        first fork1 then step2;
        first step2 then join1;
        first join1 then 'test 3';
        first 'Set Target Temperature' then 'Hold Temperature';
    }

    use case def test7 {
        actor surgeon : Surgeon;
        actor patryk : Patryk;
        first start then done;
    }
}
