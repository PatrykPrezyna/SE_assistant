package NewProject {
    private import ScalarValues::*;
    private import Stakeholders::*;
    private import Context::*;

    doc /*
    A new project. Say what the system is, in a sentence or two.
    */

    use case def CleanClassroom {
        subject dayCareVacuumCleaner : DayCareVacuumCleaner {
            perform InitialCheck;
            perform StayInStation;
            perform ReportFaultToStation;
            perform MoveOutOfCloset;
            perform ScanClassroom;
            perform CleanFloor;
            perform ScanToy;
            perform BringToUnknownShelf;
            perform CheckForDamage;
            perform SendPictureToDirector;
            perform BringToDangerousShelf;
            perform BringToShelf;
            perform CheckFloorIsClear;
            perform ReturnToChargingStation;
            perform UploadReport;
        }
        actor chargingStation : ChargingStation {
            perform DetectOpenDoor;
            perform CheckCleaningTime;
            perform DispatchVacuum;
            perform SendEmailToService;
        }
        actor cleaningPersonnel : CleaningPersonnel {
            perform ReviewCleaningReport;
        }
        actor toys : Toys;
        action DetectOpenDoor;
        action CheckCleaningTime;
        action DispatchVacuum;
        action InitialCheck;
        action StayInStation;
        action ReportFaultToStation;
        action SendEmailToService;
        action MoveOutOfCloset;
        action ScanClassroom;
        action CleanFloor;
        action ScanToy;
        action BringToUnknownShelf;
        action CheckForDamage;
        action SendPictureToDirector;
        action BringToDangerousShelf;
        action BringToShelf;
        action CheckFloorIsClear;
        action ReturnToChargingStation;
        action UploadReport;
        action ReviewCleaningReport;
        decide decide1;
        if timeIsGood then DispatchVacuum;
        else merge3;
        decide decide2;
        if checkIsOk then MoveOutOfCloset;
        else StayInStation;
        decide decide3;
        if toyDetected then ScanToy;
        else merge2;
        decide decide4;
        if recognised then CheckForDamage;
        else BringToUnknownShelf;
        decide decide5;
        if damaged then SendPictureToDirector;
        else BringToShelf;
        decide decide6;
        if floorIsClear then ReturnToChargingStation;
        else merge1;
        merge merge1;
        merge merge2;
        merge merge3;
        attribute timeIsGood : Boolean;
        attribute checkIsOk : Boolean;
        attribute toyDetected : Boolean;
        attribute recognised : Boolean;
        attribute damaged : Boolean;
        attribute floorIsClear : Boolean;
        first start then DetectOpenDoor;
        first DetectOpenDoor then CheckCleaningTime;
        first CheckCleaningTime then decide1;
        first DispatchVacuum then InitialCheck;
        first InitialCheck then decide2;
        first StayInStation then ReportFaultToStation;
        first ReportFaultToStation then SendEmailToService;
        first SendEmailToService then merge3;
        first MoveOutOfCloset then ScanClassroom;
        first ScanClassroom then merge1;
        first merge1 then CleanFloor;
        first CleanFloor then decide3;
        first ScanToy then decide4;
        first CheckForDamage then decide5;
        first SendPictureToDirector then BringToDangerousShelf;
        first BringToDangerousShelf then merge2;
        first BringToShelf then merge2;
        first BringToUnknownShelf then merge2;
        first merge2 then CheckFloorIsClear;
        first CheckFloorIsClear then decide6;
        first ReturnToChargingStation then UploadReport;
        first merge3 then done;
        first UploadReport then ReviewCleaningReport;
        first ReviewCleaningReport then merge3;
    }

    use case def LearnEnvironment {
        subject dayCareVacuumCleaner : DayCareVacuumCleaner {
            perform ScanLayout;
            perform MapShelves;
            perform CreateEnvironmentModel;
            perform ReturnToStart;
        }
        actor cleaningPersonnel : CleaningPersonnel {
            perform StartLearningMode;
        }
        actor classroom : Classroom;
        action StartLearningMode;
        action ScanLayout;
        action MapShelves;
        action CreateEnvironmentModel;
        action ReturnToStart;
        first start then StartLearningMode;
        first StartLearningMode then ScanLayout;
        first ScanLayout then MapShelves;
        first MapShelves then CreateEnvironmentModel;
        first CreateEnvironmentModel then ReturnToStart;
        first ReturnToStart then done;
    }
}
