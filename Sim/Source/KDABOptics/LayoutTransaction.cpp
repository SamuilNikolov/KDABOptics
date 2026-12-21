#include "OpticsFeed.h"
#include "Dom/JsonObject.h"
#include "Components/SceneComponent.h"

// Change the physical arrangement and the intrinsics in one game-thread
// transaction. Unlike pose samples this is a cut, never a tween.
bool AOpticsFeed::ConsumeLayout(const TSharedPtr<FJsonObject>& J,double Now) {
    if(!J || J->Values.Num()!=4) return false;
    const TArray<TSharedPtr<FJsonValue>>* Rows=nullptr;
    double Stamp;
    if(!J->HasTypedField<EJson::Number>(TEXT("t")) || !J->TryGetNumberField(TEXT("t"),Stamp) ||
       !FMath::IsFinite(Stamp) || Stamp<0 || Stamp>1.e11 || Stamp<=LayoutStamp ||
       !J->TryGetArrayField(TEXT("cameras"),Rows) || !Rows || Rows->Num()!=6) return false;
    FSensorModel Proposed[6];
    FOpticsTrack* Targets[6];
    FOpticsSample Pose[6];
    for(int32 I=0;I<6;++I) {
        const auto& Element=(*Rows)[I];
        if(!Element || Element->Type!=EJson::Object) return false;
        const auto& Row=Element->AsObject();
        if(!Row || Row->Values.Num()!=15) return false;
        const FString Name=FString::Printf(TEXT("cam%d"),I);
        auto* Track=Tracks.Find(Name);
        if(!Track || !Track->Relative || Track->PoseStamp>=Stamp ||
           Track->Parts.Num()!=1 || !Track->Parts[0].IsValid() ||
           !Track->Parts[0]->GetRootComponent()) return false;
        Targets[I]=Track;
        double Forward,Right,Up,Heading,Pitch,Roll;
        const auto Read=[&](const TCHAR* Key,double& V,double Limit) {
            return Row->HasTypedField<EJson::Number>(Key) && Row->TryGetNumberField(Key,V) &&
                FMath::IsFinite(V) && FMath::Abs(V)<=Limit;
        };
        if(!Read(TEXT("forward"),Forward,10.) || !Read(TEXT("right"),Right,10.) ||
           !Read(TEXT("up"),Up,10.) || !Read(TEXT("heading"),Heading,360.) ||
           !Read(TEXT("pitch"),Pitch,90.) || !Read(TEXT("roll"),Roll,180.)) return false;
        Pose[I]=FOpticsSample{Stamp,FVector(Forward,Right,Up)*100.,FRotator(Pitch,Heading,Roll).Quaternion()};
        const TSharedPtr<FJsonObject> Intrinsics=MakeShared<FJsonObject>();
        Intrinsics->SetNumberField(TEXT("t"),Stamp);
        Intrinsics->SetStringField(TEXT("id"),Name);
        Intrinsics->SetStringField(TEXT("kind"),TEXT("calibration"));
        for(const TCHAR* Key:{TEXT("ev"),TEXT("fov"),TEXT("cx_norm"),TEXT("cy_norm"),TEXT("focal_norm"),
                              TEXT("k1"),TEXT("k2"),TEXT("k3"),TEXT("k4")}) {
            if(!Row->HasTypedField<EJson::Number>(Key)) return false;
            Intrinsics->SetNumberField(Key,Row->GetNumberField(Key));
        }
        if(!ApplyLens(I,Intrinsics,true,&Proposed[I])) return false;
    }
    // All channels have passed both monotonic clocks and all range checks.
    // The normal pose evaluation later in the same Tick applies these cuts.
    for(int32 I=0;I<6;++I) {
        Sensors[I]=Proposed[I];
        auto& Track=*Targets[I];
        Track.Samples.Reset();
        Track.Samples.Add(Pose[I]);
        Track.ClockOffset=Now-Stamp;
        Track.LastArrival=Now;
        Track.PoseStamp=Stamp;
        Track.Grouped=false;
    }
    LayoutStamp=Stamp;
    UE_LOG(LogTemp,Display,TEXT("Optics six-eye layout applied t=%.6f"),Stamp);
    return true;
}
