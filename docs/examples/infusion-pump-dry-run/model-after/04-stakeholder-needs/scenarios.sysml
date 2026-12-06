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
        }
        action SetTargetTemperature;
        action StartInfusion;
        action HoldTemperature;
        action DeliverFluid;
        action StopInfusion;
        first start then SetTargetTemperature;
        first SetTargetTemperature then StartInfusion;
        first StartInfusion then HoldTemperature;
        first HoldTemperature then DeliverFluid;
        first DeliverFluid then StopInfusion;
        first StopInfusion then done;
    }
}
