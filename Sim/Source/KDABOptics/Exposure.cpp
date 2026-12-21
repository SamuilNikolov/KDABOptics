#include "OpticsFeed.h"
#include "Dom/JsonObject.h"
#include "Engine/TextureRenderTarget2D.h"

namespace {
bool Bounded(const TSharedPtr<FJsonObject>& Item,const TCHAR* Key,double& Value,double Limit) {
    return Item.IsValid() && Item->HasTypedField<EJson::Number>(Key) &&
           Item->TryGetNumberField(Key,Value) && FMath::IsFinite(Value) && Value>=0. && Value<=Limit;
}
}

bool FOpticsNoise::Load(const TSharedPtr<FJsonObject>& Item) {
    double Count,Read,Key;
    if(!Bounded(Item,TEXT("electrons"),Count,1.e6)||!Bounded(Item,TEXT("read_e"),Read,100.)||
       !Bounded(Item,TEXT("seed"),Key,2147483647.)||Key!=double(uint32(Key))||
       (Count==0.?Read>0.:Count<64.)) return false;
    Electrons=float(Count);
    ReadNoise=float(Read);
    Seed=uint32(Key);
    return true;
}

FOpticsNoise AOpticsFeed::NoiseFor(int32 Index) const {
    if(Sequence) return Exposure.Noise;
    FOpticsNoise Model=Sensors[Index].Noise;
    // A deterministic comparison can repeat the same variates at the
    // same replay instant despite different startup delays or retries.
    if(Model.Electrons>0) Model.Seed+=MatchNoiseClock
        ? uint32(FMath::RoundToInt64(Playhead*100000.)) : uint32(LiveFrame);
    return Model;
}

bool AOpticsFeed::LoadExposures(const TSharedPtr<FJsonObject>& Job) {
    if(!Job->HasField(TEXT("exposures"))) return true;
    const TArray<TSharedPtr<FJsonValue>>* Rows=nullptr;
    if(!Job->TryGetArrayField(TEXT("exposures"),Rows)||Rows->Num()!=FrameSchedule.Num()) return false;
    int32 Count=0;
    for(int32 I=0;I<Rows->Num();++I) {
        if(!(*Rows)[I].IsValid()||(*Rows)[I]->Type!=EJson::Object) return false;
        auto Row=(*Rows)[I]->AsObject();
        FOpticsExposure E;
        double N;
        if(!E.Noise.Load(Row)||!Bounded(Row,TEXT("shutter_ms"),E.DurationMs,100)||
           !Bounded(Row,TEXT("samples"),N,15)||N!=double(int32(N))||int32(N)%2!=1||
           (N==1)!=(E.DurationMs==0.)||FrameSchedule[I]<.0005*E.DurationMs||
           FrameSchedule[I]+.0005*E.DurationMs>1.e8) return false;
        E.Samples=int32(N);
        Count+=E.Samples;
        ExposureSchedule.Add(E);
    }
    if(Count>640||int64(Count)*6*Edge*Edge>1500000000LL) return false;
    if(Count>Rows->Num()) {
        PreviousLight=NewObject<UTextureRenderTarget2D>(this);
        PreviousLight->bCanCreateUAV=true;
        PreviousLight->InitCustomFormat(3*Edge,2*Edge,PF_FloatRGBA,true);
        PreviousLight->UpdateResourceImmediate(true);
    }
    UE_LOG(LogTemp,Display,TEXT("Optics shutter schedule %d temporal samples"),Count);
    return true;
}
