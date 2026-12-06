package Scenarios {
    private import Context::*;
    private import Stakeholders::*;

    use case def DeliverInfusion {
        actor surgeon : Surgeon {
            perform SetTargetTemperature;
        }
        actor nurse : Nurse {
            perform StartInfusion;
            perform StopInfusion;
        }
        actor infusionPump : InfusionPump {
            perform HoldTemperature;
            perform DeliverFluid;
            perform RaiseAlarm;
        }
        action SetTargetTemperature;
        action StartInfusion;
        action HoldTemperature;
        action DeliverFluid;
        action StopInfusion;
        action RaiseAlarm;
        decide decide1;
        merge merge1;
        attribute stable : Boolean;
        first start then SetTargetTemperature;
        first SetTargetTemperature then StartInfusion;
        first StartInfusion then HoldTemperature;
        first StopInfusion then done;
        first HoldTemperature then decide1;
        if stable then DeliverFluid;
        else RaiseAlarm;
        first DeliverFluid then merge1;
        first RaiseAlarm then merge1;
        first merge1 then StopInfusion;
    }
}
