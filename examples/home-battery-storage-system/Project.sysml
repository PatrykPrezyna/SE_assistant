package Project {
    part def HomeBatteryStorageSystem {
        doc /* The HomeBatteryStorageSystem stores 10 kWh of surplus solar energy in a wall-mounted battery for single-family homes. It powers the house at night, provides backup during outages, and enables demand-response participation, helping homeowners save on electricity bills and gain energy independence. */
    }

    use case def GridOutageBackup {
        actor homeBatteryStorageSystem : HomeBatteryStorageSystem {
            perform DetectGridVoltageLoss;
            perform OpenGridDisconnectRelay;
            perform SwitchToGridFormingMode;
            perform SupplyCriticalLoads;
            perform NotifyHomeownerOfOutage;
            perform MonitorStateOfChargeAndShedLoads;
            perform ResynchronizeAndCloseRelay;
            perform RechargeFromPVAndGrid;
        }
        actor utilityGrid : UtilityGrid {
            perform DetectGridReturn;
        }
        actor homeowner : Homeowner {
            perform ViewOutageNotificationAndBackupTime;
        }
        action DetectGridVoltageLoss;
        action OpenGridDisconnectRelay;
        action SwitchToGridFormingMode;
        action SupplyCriticalLoads;
        action NotifyHomeownerOfOutage;
        action MonitorStateOfChargeAndShedLoads;
        action DetectGridReturn;
        action ResynchronizeAndCloseRelay;
        action RechargeFromPVAndGrid;
        action ViewOutageNotificationAndBackupTime;
        first start then DetectGridVoltageLoss;
        first DetectGridVoltageLoss then OpenGridDisconnectRelay;
        first OpenGridDisconnectRelay then SwitchToGridFormingMode;
        first SwitchToGridFormingMode then SupplyCriticalLoads;
        first SupplyCriticalLoads then NotifyHomeownerOfOutage;
        first MonitorStateOfChargeAndShedLoads then DetectGridReturn;
        first DetectGridReturn then ResynchronizeAndCloseRelay;
        first ResynchronizeAndCloseRelay then RechargeFromPVAndGrid;
        first RechargeFromPVAndGrid then done;
        first NotifyHomeownerOfOutage then ViewOutageNotificationAndBackupTime;
        first ViewOutageNotificationAndBackupTime then MonitorStateOfChargeAndShedLoads;
    }

    use case def DailySolarSelfConsumption {
        actor rooftopPVArray : RooftopPVArray {
            perform ProduceSurplusSolarPower;
        }
        actor homeBatteryStorageSystem : HomeBatteryStorageSystem {
            perform ChargeBatteryFromSurplus;
            perform DischargeBatteryToCoverLoad;
            perform BatteryReachesReserveSoC;
            perform ImportFromGrid;
        }
        actor homeElectricalPanel : HomeElectricalPanel {
            perform EveningLoadExceedsPVProduction;
        }
        actor homeowner : Homeowner {
            perform ReviewSavingsInApp;
        }
        action ProduceSurplusSolarPower;
        action ChargeBatteryFromSurplus;
        action EveningLoadExceedsPVProduction;
        action DischargeBatteryToCoverLoad;
        action BatteryReachesReserveSoC;
        action ImportFromGrid;
        action ReviewSavingsInApp;
        first start then ProduceSurplusSolarPower;
        first ProduceSurplusSolarPower then ChargeBatteryFromSurplus;
        first ChargeBatteryFromSurplus then EveningLoadExceedsPVProduction;
        first EveningLoadExceedsPVProduction then DischargeBatteryToCoverLoad;
        first DischargeBatteryToCoverLoad then BatteryReachesReserveSoC;
        first BatteryReachesReserveSoC then ImportFromGrid;
        first ImportFromGrid then ReviewSavingsInApp;
        first ReviewSavingsInApp then done;
    }

    use case def DemandResponseEvent {
        actor utilityDemandResponseServer : UtilityDemandResponseServer {
            perform UtilityDRServerSendsDischargDispatch;
        }
        actor homeBatteryStorageSystem : HomeBatteryStorageSystem {
            perform SystemChecksSoCAboveBackupReserve;
            perform SystemAcceptsEventAndNotifiesHomeowner;
            perform SystemDischargesAtRequestedPowerAndExportsToGrid;
            perform SystemStopsAtEventEndOrReserveSoC;
            perform SystemSendsPerformanceReportToDRServer;
        }
        actor homeowner : Homeowner {
            perform HomeownerViewsDREventNotification;
        }
        actor utilityGrid : UtilityGrid;
        action UtilityDRServerSendsDischargDispatch;
        action SystemChecksSoCAboveBackupReserve;
        action SystemAcceptsEventAndNotifiesHomeowner;
        action SystemDischargesAtRequestedPowerAndExportsToGrid;
        action SystemStopsAtEventEndOrReserveSoC;
        action SystemSendsPerformanceReportToDRServer;
        action HomeownerViewsDREventNotification;
        first start then UtilityDRServerSendsDischargDispatch;
        first UtilityDRServerSendsDischargDispatch then SystemChecksSoCAboveBackupReserve;
        first SystemChecksSoCAboveBackupReserve then SystemAcceptsEventAndNotifiesHomeowner;
        first SystemDischargesAtRequestedPowerAndExportsToGrid then SystemStopsAtEventEndOrReserveSoC;
        first SystemStopsAtEventEndOrReserveSoC then SystemSendsPerformanceReportToDRServer;
        first SystemSendsPerformanceReportToDRServer then done;
        first SystemAcceptsEventAndNotifiesHomeowner then HomeownerViewsDREventNotification;
        first HomeownerViewsDREventNotification then SystemDischargesAtRequestedPowerAndExportsToGrid;
    }
}
