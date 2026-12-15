package NewProject {
    private import Stakeholders::*;

    part def SmartBreadMaker {
        doc /* A countertop bread maker that automatically bakes fresh bread on a schedule you set, stores enough ingredients for five loaves, offers multiple bread varieties, and slices fresh bread. Your housekeeper refills the ingredient storage, and you order new ingredients through your AI assistant. */
    }

    use case def CustomerSchedulesAndBakesBread {
        subject smartBreadMaker : SmartBreadMaker {
            perform TakeIngredientsInOrder;
            perform MixIngredients;
            perform BakeBread;
            perform OpenToCool;
            perform CutFirstSlice;
            perform SendNotification;
            perform 'shoiw type';
        }
        actor busyParent : BusyParent {
            perform DecideToBakeBread;
            perform CheckAvailableBreadTypes;
            perform LearnAboutBreadTypes;
            perform SelectBreadType;
            perform SetReadyTime;
        }
        action DecideToBakeBread;
        action CheckAvailableBreadTypes;
        action LearnAboutBreadTypes;
        action SelectBreadType;
        action SetReadyTime;
        action TakeIngredientsInOrder;
        action MixIngredients;
        action BakeBread;
        action OpenToCool;
        action CutFirstSlice;
        action SendNotification;
        action 'shoiw type';
        first start then DecideToBakeBread;
        first DecideToBakeBread then CheckAvailableBreadTypes;
        first CheckAvailableBreadTypes then 'shoiw type';
        first 'shoiw type' then LearnAboutBreadTypes;
        first LearnAboutBreadTypes then SelectBreadType;
        first SelectBreadType then SetReadyTime;
        first SetReadyTime then TakeIngredientsInOrder;
        first TakeIngredientsInOrder then MixIngredients;
        first MixIngredients then BakeBread;
        first BakeBread then OpenToCool;
        first OpenToCool then CutFirstSlice;
        first CutFirstSlice then SendNotification;
        first SendNotification then done;
    }
}
