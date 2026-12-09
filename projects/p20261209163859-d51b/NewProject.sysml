package NewProject {
    doc /*
    A new project. Say what the system is, in a sentence or two.
    */

    use case def CleanClassroom {
        actor cleaningPersonnel : CleaningPersonnel {
            perform OpenCloset;
            perform RetrieveVacuum;
        }
        actor dayCareVacuumCleaner : DayCareVacuumCleaner {
            perform StartVacuum;
            perform ScanClassroom;
            perform FindObject;
            perform TakePicture;
            perform CheckDatabase;
            perform GrabAndPlace;
            perform PlaceOnUnknownShelf;
            perform CheckForDamage;
            perform SendPictureToDirector;
            perform ContinueScanning;
            perform PlaceOnDangerousShelf;
            perform ReturnToChargingStation;
        }
        actor toys : Toys;
        actor chargingStation : ChargingStation;
        action OpenCloset;
        action RetrieveVacuum;
        action StartVacuum;
        action ScanClassroom;
        action FindObject;
        action TakePicture;
        action CheckDatabase;
        action GrabAndPlace;
        action PlaceOnUnknownShelf;
        action CheckForDamage;
        action SendPictureToDirector;
        action ContinueScanning;
        action PlaceOnDangerousShelf;
        action ReturnToChargingStation;
        decide decide1;
        decide decide2;
        merge merge1;
        merge merge2;
        attribute identified : Boolean;
        attribute damaged : Boolean;
        first start then OpenCloset;
        first OpenCloset then RetrieveVacuum;
        first RetrieveVacuum then StartVacuum;
        first StartVacuum then ScanClassroom;
        first ScanClassroom then FindObject;
        first FindObject then TakePicture;
        first TakePicture then CheckDatabase;
        first CheckDatabase then decide1;
        if identified then GrabAndPlace;
        else PlaceOnUnknownShelf;
        first GrabAndPlace then merge1;
        first PlaceOnUnknownShelf then merge1;
        first merge1 then CheckForDamage;
        first CheckForDamage then decide2;
        if damaged then SendPictureToDirector;
        else merge2;
        first SendPictureToDirector then PlaceOnDangerousShelf;
        first PlaceOnDangerousShelf then merge2;
        first merge2 then ContinueScanning;
        first ContinueScanning then ReturnToChargingStation;
        first ReturnToChargingStation then done;
    }

    use case def LearnEnvironment {
        actor cleaningPersonnel : CleaningPersonnel {
            perform StartLearningMode;
        }
        actor dayCareVacuumCleaner : DayCareVacuumCleaner {
            perform ScanLayout;
            perform MapShelves;
            perform CreateEnvironmentModel;
            perform ReturnToStart;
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
