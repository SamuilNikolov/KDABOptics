#include "OpticsFeed.h"
#include <cstring>
#include "OpticalStream.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "HAL/FileManager.h"
#include "CesiumGeoreference.h"
#include "Cesium3DTileset.h"
#include "CesiumCameraManager.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "Components/SkyLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Common/UdpSocketBuilder.h"
#include "Dom/JsonObject.h"
#include "EngineUtils.h"
#include "Serialization/JsonSerializer.h"
#include "SocketSubsystem.h"
#include "Sockets.h"
#include "Modules/ModuleManager.h"
IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl,KDABOptics,"KDABOptics");

namespace {
// Opt-in offscreen control. Replace just the textured body slot on the two
// moving twins. Keep the original mesh, glass, propellers and parked fleet.
bool OverrideDiamondPaint(AActor* Actor,const FString& Id,const FString& Finish) {
    auto* Body=Actor?Cast<UStaticMeshComponent>(Actor->GetRootComponent()):nullptr;
    if(!Body) return false;
    const TCHAR* Paint=nullptr;
    if(Finish==TEXT("white")) Paint=TEXT("/Game/OpticalFinishes/DA42/Paint.Paint");
    if(Finish==TEXT("blue")) Paint=TEXT("/Game/OpticalFinishes/DA42/Blue.Blue");
    if(Finish==TEXT("red")) Paint=TEXT("/Game/OpticalFinishes/C172P/Red.Red");
    if(!Paint) return false;
    const FString Original=Id==TEXT("DA42")?TEXT("Texture_22a52d1203"):TEXT("M_DiamondBody");
    int32 Target=INDEX_NONE;
    for(int32 Slot=0;Slot<Body->GetNumMaterials();++Slot) {
        const auto* Mat=Body->GetMaterial(Slot);
        if(Mat && Mat->GetName()==Original) {
            if(Target!=INDEX_NONE) return false;
            Target=Slot;
        }
    }
    if(Target==INDEX_NONE) return false;
    auto* Material=LoadObject<UMaterialInterface>(nullptr,Paint);
    if(!Material) return false;
    Body->SetMaterial(Target,Material);
    if(Body->GetMaterial(Target)!=Material) return false;
    UE_LOG(LogTemp,Display,TEXT("Optics Diamond paint %s %s slot %d"),*Id,*Finish,Target);
    return true;
}
}

void AOpticsFeed::AdvancePreview(ACesium3DTileset* Site, FVector Eye, bool RegisterViews) {
    if(!Site || GetWorld()->IsGameWorld()) return;
    if(RegisterViews) {
        auto* PreviewManager=ACesiumCameraManager::GetDefaultCameraManager(this);
        if(!PreviewManager) return;
        for(int i=0;i<6;++i) {
            PreviewManager->AddCamera(FCesiumCamera(FVector2D(1536,1536),Eye,
                FRotator(i<4?0:(i==4?90:-90),i<4?90*i:0,0),92));
        }
    }
    Site->Tick(1.f/60.f);
}

AOpticsFeed::AOpticsFeed() {
    PrimaryActorTick.bCanEverTick=true;
    PrimaryActorTick.TickGroup=TG_PrePhysics;
}
void AOpticsFeed::BeginPlay() {
    Super::BeginPlay();
    const TCHAR* Command=FCommandLine::Get();
    const bool Standalone=FParse::Param(Command,TEXT("game"))&&FParse::Param(Command,TEXT("RenderOffscreen"));
    // Bounded lifetime applies only to a dedicated offscreen lab run, never PIE.
    if(Standalone && FParse::Param(Command,TEXT("OpticsStream")) &&
            FParse::Value(Command,TEXT("OpticsLabSeconds="),LabSeconds)) {
        LabSeconds=FMath::Clamp(LabSeconds,5.,36000.);
        SampleOnly=FParse::Param(Command,TEXT("OpticsSampleOnly")) && FParse::Param(Command,TEXT("RenderOffscreen"));
        FParse::Value(Command,TEXT("OpticsLabParent="),LabParent);
        // A bounded unattended trial can finish as soon as the final
        // recorded image is flushed. Never accept a path from the parent.
        FString Key;
        FGuid Trial;
        if(LabParent && FParse::Param(Command,TEXT("RenderOffscreen")) &&
           FParse::Param(Command,TEXT("unattended")) &&
           FParse::Value(Command,TEXT("OpticsTrialKey="),Key) &&
           FGuid::ParseExact(Key,EGuidFormats::Digits,Trial) && Trial.IsValid()) {
            CompletionMarker=FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("TrialSignals"),
                Trial.ToString(EGuidFormats::Digits).ToLower()+TEXT(".complete"));
        }
        int32 StepHz=0;
        if(FParse::Value(Command,TEXT("OpticsStepHz="),StepHz) && StepHz>=1 && StepHz<=90) {
            EvaluationHz=StepHz;
            MatchNoiseClock=FParse::Param(Command,TEXT("OpticsMatchNoise"));
            UE_LOG(LogTemp,Display,TEXT("Optics deterministic replay %d Hz per rendered sample"),EvaluationHz);
        }
    }
    StreamTest=Standalone&&FParse::Param(Command,TEXT("OpticsStreamTest"));
    for(TActorIterator<AActor> It(GetWorld());It;++It) {
        if(auto* Site=Cast<ACesium3DTileset>(*It)) Terrain=Site;
        if(auto* Ref=Cast<ACesiumGeoreference>(*It)) Geo=Ref;
        if(auto* Light=It->FindComponentByClass<UDirectionalLightComponent>()) Sun=Light;
        if(auto* Sky=It->FindComponentByClass<USkyLightComponent>()) Fill=Sky;
        if(auto* Fog=It->FindComponentByClass<UExponentialHeightFogComponent>()) Haze=Fog;
        for(const FName Tag: It->Tags) {
            FString Id=Tag.ToString();
            if(!Id.RemoveFromStart(TEXT("optics:"))) continue;
            auto& T=Tracks.FindOrAdd(Id);
            T.Relative=Id.StartsWith(TEXT("cam"));
            T.Parts.Add(*It);
        }
    }
    if(!Geo.IsValid() || Port<1024 || Port>65535) {
        UE_LOG(LogTemp,Error,TEXT("Optics: invalid site or port"));
        if(StreamTest||LabSeconds>0) FPlatformMisc::RequestExit(false);
        return;
    }
    if(EnhancedScenery || FParse::Param(Command,TEXT("OpticsScenic"))) {
        const bool WithParking=ParkedAircraft && !FParse::Param(Command,TEXT("OpticsNoParking"));
        if(!PrepareScenicSite(Terrain.Get(),WithParking)) {
            UE_LOG(LogTemp,Error,TEXT("Optics could not load the enhanced local airport"));
            if(StreamTest||LabSeconds>0) FPlatformMisc::RequestExit(false);
            return;
        }
    }
    if(!FParse::Param(Command,TEXT("FixedAirframes"))) for(auto& Pair:Tracks) {
        auto& T=Pair.Value;
        if(T.Relative || Pair.Key==TEXT("rig")) continue;
        if(T.Parts.Num()!=1 || !FitSections(T.Parts[0].Get(),Pair.Key,T))
            UE_LOG(LogTemp,Warning,TEXT("Optics retaining static airframe %s"),*Pair.Key);
    }
    FString Finish;
    if(Standalone && FParse::Value(Command,TEXT("OpticsDiamondPaint="),Finish)) {
        for(const FString& Id:TArray<FString>{TEXT("DA42"),TEXT("DA62")}) {
            auto* Track=Tracks.Find(Id);
            if(!Track || Track->Parts.Num()!=1 || Track->Joints.IsEmpty() ||
               !OverrideDiamondPaint(Track->Parts[0].Get(),Id,Finish)) {
                UE_LOG(LogTemp,Error,TEXT("Optics Diamond paint setup failed for %s"),*Id);
                FPlatformMisc::RequestExit(false);
                return;
            }
        }
        DiamondPaint=Finish;
    }
    StartImaging();
    if(!Atlas && (Edge==3840 || FParse::Param(Command,TEXT("OpticsSingleUHD")))) {
        if(Standalone) FPlatformMisc::RequestExit(false);
        return;
    }
    if(FParse::Param(Command,TEXT("OpticsHybrid")) && (!ScenicActive || !BeginHybrid())) {
        UE_LOG(LogTemp,Error,TEXT("Hybrid scene initialization failed"));
        if(Standalone) FPlatformMisc::RequestExit(false);
        return;
    }
    Sequence=FParse::Param(FCommandLine::Get(),TEXT("OpticsSequence"));
    ControlQA=!Sequence&&!QA&&FParse::Param(FCommandLine::Get(),TEXT("OpticsControlQA"));
    if(!QA&&LoadCircuits()) {
        ReplayRunning=Sequence||(AutoReplay&&!FParse::Param(FCommandLine::Get(),TEXT("StaticOptics")));
        FParse::Value(FCommandLine::Get(),TEXT("ReplayRate="),Rate);
        FParse::Value(FCommandLine::Get(),TEXT("ReplayStart="),Playhead);
        Rate=FMath::Clamp(Rate,0.,16.);
        Playhead=FMath::Clamp(Playhead,0.,1.e8);
    }
    if(Sequence) {
        if(!ReplayRunning||!LoadSchedule()) {
            UE_LOG(LogTemp,Error,TEXT("Optics sequence initialization failed"));
            FPlatformMisc::RequestExit(false);
        }
        return;
    }
    Socket=FUdpSocketBuilder(TEXT("OpticsLocal")).AsNonBlocking()
        .BoundToAddress(FIPv4Address(127,0,0,1)).BoundToPort(Port).WithReceiveBufferSize(1024*1024);
    if(!Socket) {
        UE_LOG(LogTemp,Error,TEXT("Optics bind failed %d"), Port);
        if(StreamTest||LabSeconds>0) FPlatformMisc::RequestExit(false);
        return;
    }
    UE_LOG(LogTemp,Display,TEXT("Optics listening 127.0.0.1:%d for %d tracks"),Port,Tracks.Num());
    StreamTest=StreamTest&&!QA&&!ControlQA;
    if(!QA&&!ControlQA&&(StreamTest||EnableFrameStream||FParse::Param(Command,TEXT("OpticsStream")))) {
        FParse::Value(Command,TEXT("OpticsStreamHz="),StreamHz);
        StreamHz=FMath::Clamp(StreamHz,1,90);
        StreamTruth=FParse::Param(Command,TEXT("OpticsStreamTruth"));
        if(Atlas) FrameStream=OpenOpticalStream(Edge);
        if(!FrameStream) {
            UE_LOG(LogTemp,Error,TEXT("Optics stream unavailable. Requires Windows, one producer and Edge <= 1536, compact single-view 1920 or the single-eye UHD profile."));
            if(StreamTest||LabSeconds>0) FPlatformMisc::RequestExit(false);
        }
    }
}
void AOpticsFeed::EndPlay(const EEndPlayReason::Type Reason) {
    if(CityFailure.IsValid()) OnCesium3DTilesetLoadFailure.Remove(CityFailure);
    CloseOpticalStream(FrameStream);
    if(Manager.IsValid()) for(auto Id:ViewIds) Manager->RemoveCamera(Id);
    if(Socket) {
        Socket->Close();
        ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->DestroySocket(Socket);
        Socket=nullptr;
    }
    UE_LOG(LogTemp,Display,TEXT("Optics accepted=%d rejected=%d"), Accepted, Rejected);
    Super::EndPlay(Reason);
}
void AOpticsFeed::UpdateCloudLight() {
    if(!DiffuseWeather || !Sun.IsValid() || !Haze.IsValid()) return;
    // Cached sky illumination already responds to cloud coverage. Reduce
    // the independent direct component and blue haze under a thick ceiling.
    const float T=FMath::Clamp(float((CloudCover-.59)/.21),0.f,1.f);
    Diffusion=T*T*(3.f-2.f*T)*FMath::Min(float(CloudDensity),1.f);
    Sun->SetDiffuseScale(1.f-.76f*Diffusion);
    Sun->SetSpecularScale(1.f-.67f*Diffusion);
    Sun->SetShadowAmount(1.f-.45f*Diffusion);
    const float Scale=WeatherLight/65000.f;
    const auto Grey=FLinearColor(4710.f,4860.f,5100.f);
    const auto Blue=FLinearColor(3800.f,4850.f,6100.f);
    const auto Fog=Blue+(Grey-Blue)*Diffusion;
    Haze->SetFogInscatteringColor(FLinearColor(Fog.R*Scale,Fog.G*Scale,Fog.B*Scale,1.f));
}
bool AOpticsFeed::ApplyWeather(const TSharedPtr<FJsonObject>& Inputs) {
    if(!Inputs.IsValid()||!Sun.IsValid()||!Fill.IsValid()||!Haze.IsValid()) return false;
    auto Number=[&](const TCHAR* Name, double& V,double Lo,double Hi) {
        return Inputs->HasTypedField<EJson::Number>(Name)&&Inputs->TryGetNumberField(Name,V)
            &&FMath::IsFinite(V)&&V>=Lo&&V<=Hi;
    };
    double Stamp,Azimuth,Elevation,Lux,Density,Factor;
    double Kelvin=6500.;
    const bool Tinted=Inputs->HasField(TEXT("sun_kelvin"));
    if(Tinted && !Number(TEXT("sun_kelvin"),Kelvin,1700,12000)) return false;
    if(!Number(TEXT("t"),Stamp,0,1.e11)||Stamp<=WeatherStamp||
       !Number(TEXT("sun_azimuth"),Azimuth,0,360)||!Number(TEXT("sun_elevation"),Elevation,-90,90)||
       !Number(TEXT("sun_lux"),Lux,0,120000)||!Number(TEXT("sky_factor"),Factor,0,3)||
       !Number(TEXT("fog_density"),Density,0,.2)) return false;
    // UE +X east, +Y south. Light rays point away from the sun.
    Sun->SetWorldRotation(FRotator(-Elevation,Azimuth+90.,0.));
    Sun->SetIntensity(float(Lux));
    Sun->SetUseTemperature(Tinted);
    if(Tinted) Sun->SetTemperature(float(Kelvin));
    WeatherLight=float(Lux);
    Fill->SetIntensity(float(Factor));
    Haze->SetFogDensity(float(Density));
    const float Scale=float(Lux/65000.);
    Haze->SetFogInscatteringColor(FLinearColor(3800*Scale,4850*Scale,6100*Scale,1.f));
    UpdateCloudLight();
    WeatherStamp=Stamp;
    // Recapture the plate while the atmosphere and real-time sky lighting converge.
    HaveBackground=false;
    LoadedFrames=0;
    // Give the sliced real-time sky capture a third cycle for illumination changes.
    WeatherFrames=MovingCapture?36:24;
    return true;
}

void AOpticsFeed::RecordWeather(TSharedRef<FJsonObject> Frame) const {
    if(!Sun.IsValid()||!Fill.IsValid()||!Haze.IsValid()) return;
    auto Data=MakeShared<FJsonObject>();
    const FRotator R=Sun->GetComponentRotation();
    Data->SetNumberField(TEXT("t"),WeatherStamp);
    Data->SetNumberField(TEXT("sun_azimuth"),FRotator::ClampAxis(R.Yaw-90.));
    Data->SetNumberField(TEXT("sun_elevation"),-R.Pitch);
    Data->SetNumberField(TEXT("sun_lux"),Sun->Intensity);
    if(Sun->bUseTemperature) Data->SetNumberField(TEXT("sun_kelvin"),Sun->Temperature);
    Data->SetNumberField(TEXT("sky_factor"),Fill->Intensity);
    Data->SetNumberField(TEXT("fog_density"),Haze->FogDensity);
    if(DiffuseWeather) Data->SetNumberField(TEXT("cloud_diffusion"),Diffusion);
    if(DropMS>0.f) Data->SetNumberField(TEXT("particle_exposure_ms"),DropMS);
    if(!WindFabric.IsEmpty()) Data->SetNumberField(TEXT("wind_indicators"),WindFabric.Num());
    static const bool HasAircraftLights=FParse::Param(FCommandLine::Get(),TEXT("OpticsLamps"));
    if(HasAircraftLights) Data->SetBoolField(TEXT("aircraft_lamps"),true);
    if(ResolveCables) Data->SetBoolField(TEXT("strand_filter"),true);
    if(SurfaceWetness!=0.f || ShimmerMicroradians!=0.f) {
        Data->SetNumberField(TEXT("wet_pavement"),CurrentWetness());
        Data->SetNumberField(TEXT("shimmer_urad"),ShimmerMicroradians);
    }
    if(PrecipStamp>=0) {
        auto P=MakeShared<FJsonObject>();
        P->SetNumberField(TEXT("t"),PrecipStamp);
        P->SetNumberField(TEXT("rain"),Precip.X); P->SetNumberField(TEXT("snow"),Precip.Y);
        P->SetNumberField(TEXT("east_mps"),Precip.Z); P->SetNumberField(TEXT("north_mps"),-Precip.W);
        Frame->SetObjectField(TEXT("precipitation"),P);
    }
    if(CloudStamp>=0) {
        auto Layer=MakeShared<FJsonObject>();
        Layer->SetNumberField(TEXT("t"),CloudStamp);
        Layer->SetNumberField(TEXT("coverage"),CloudCover);
        Layer->SetNumberField(TEXT("density"),CloudDensity);
        Layer->SetNumberField(TEXT("base_m"),CloudBaseM);
        Layer->SetNumberField(TEXT("thickness_m"),CloudDepthM);
        if(!ActiveDecks.IsEmpty()) Layer->SetArrayField(TEXT("layers"),ActiveDecks);
        Layer->SetNumberField(TEXT("study"),CloudStudy);
        Layer->SetNumberField(TEXT("noise_factor"),NoiseFactor);
        Layer->SetNumberField(TEXT("layout_factor"),LayoutFactor);
        Data->SetObjectField(TEXT("clouds"),Layer);
    }
    Frame->SetObjectField(TEXT("weather"),Data);
}

bool AOpticsFeed::Consume(const FString& Payload,double Now) {
    TSharedPtr<FJsonObject> J;
    if(!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Payload),J)||!J.IsValid()) return false;
    FString Id,Kind;
    if(!J->TryGetStringField(TEXT("id"),Id)||!J->TryGetStringField(TEXT("kind"),Kind)) return false;
    auto* T=Tracks.Find(Id);
    if(!Geo.IsValid()) return false;
    auto Field=[&](const TCHAR* Key,double& V,double Max) {
        return J->TryGetNumberField(Key,V)&&FMath::IsFinite(V)&&FMath::Abs(V)<=Max;
    };
    double S,X,Y;
    if(Kind==TEXT("poses")) return Id==TEXT("scene") && ConsumePoses(J,true,Now);
    if(Kind==TEXT("layout")) return Id==TEXT("rig") && ConsumeLayout(J,Now);
    if(Kind==TEXT("weather")&&Id==TEXT("site")) return ApplyWeather(J);
    if(Kind==TEXT("clouds")&&Id==TEXT("site")) return ApplyClouds(J);
    if(Kind==TEXT("precipitation")&&Id==TEXT("site")) {
        double East,North;
        if(!Field(TEXT("t"),S,1.e11)||S<0||S<=PrecipStamp||
           !Field(TEXT("rain"),X,1)||X<0||!Field(TEXT("snow"),Y,1)||Y<0||
           !Field(TEXT("east_mps"),East,30)||!Field(TEXT("north_mps"),North,30)) return false;
        Precip=FVector4f(float(X),float(Y),float(East),float(-North));
        PrecipStamp=S;
        return true;
    }
    if(Kind==TEXT("replay") && Id==TEXT("fleet") && ReplayHz>0) {
        if(!Field(TEXT("t"),S,1.e11)||S<0||S<=ReplayCommand||
           !Field(TEXT("seconds"),X,1.e8)||X<0||!Field(TEXT("rate"),Y,16)||Y<0) return false;
        Playhead=X; Rate=Y; ReplayCommand=S; ReplayRunning=true; PreviousTick=Now;
        for(auto& Pair:Tracks) if(Pair.Value.Circuit.Num()) {
            Pair.Value.Samples.Reset();
            Pair.Value.ManualMotion=false;
        }
        UE_LOG(LogTemp,Display,TEXT("Optics replay seek=%.3f rate=%.3f"),Playhead,Rate);
        return true;
    }
    if(!T) return false;
    if(Kind==TEXT("format") && T->Relative) {
        const int32 I=FCString::Atoi(*Id.Right(1));
        double P,A,F,D;
        if(I<0||I>=6||J->Values.Num()!=7||!Field(TEXT("t"),S,1.e11)||S<0||S<=Sensors[I].FormatStamp||
           !Field(TEXT("projection"),P,3)||P<0||P!=int(P)||!Field(TEXT("fit"),F,2)||F<0||F!=int(F)||
           !Field(TEXT("aspect"),A,2.5)||A<1||!Field(TEXT("fov"),D,P==1?155.:240.)||
           D<(DirectCapture?4.:30.)||(P==1 && F==0))return false;
        FSensorModel& L=Sensors[I];
        if(S<=L.LastUpdate)return false;
        L.FormatStamp=L.LastUpdate=S;
        L.Aspect=float(A);L.Fit=int32(F);L.Projection=int32(P);L.Fov=float(D);
        L.K=FVector4f(0,0,0,0);L.RelativeFocal=0;L.Cx=L.Cy=.5f;
        return true;
    }
    if(Kind==TEXT("response") && T->Relative) {
        const int32 I=FCString::Atoi(*Id.Right(1));
        if(I<0 || I>=6 || J->Values.Num()!=7 || !J->HasTypedField<EJson::Number>(TEXT("t")) ||
           !Field(TEXT("t"),S,1e11) || S<0 || S<=Sensors[I].LastResponse) return false;
        const TCHAR* Keys[]={TEXT("sigma_center_px"),TEXT("sigma_rim_px"),TEXT("falloff_ev"),TEXT("fringe_px")};
        const double Limit[]={1.6,1.6,4.,2.};
        FVector4f Next(0,0,0,0);
        for(int32 K=0;K<4;++K) {
            if(!J->HasTypedField<EJson::Number>(Keys[K]) || !Field(Keys[K],X,Limit[K]) || (K!=3 && X<0)) return false;
            Next[K]=float(X);
        }
        Sensors[I].Response=Next;
        Sensors[I].LastResponse=S;
        return true;
    }
    if(Kind==TEXT("noise") && T->Relative) {
        const int32 I=FCString::Atoi(*Id.Right(1));
        if(I<0||I>=6||!J->HasTypedField<EJson::Number>(TEXT("t"))||
           !Field(TEXT("t"),S,1e11)||S<0||S<=Sensors[I].LastNoise||
           !Sensors[I].Noise.Load(J)) return false;
        Sensors[I].LastNoise=S;
        return true;
    }
    if(Kind==TEXT("animation")) {
        if(T->Joints.IsEmpty() || !J->HasTypedField<EJson::Number>(TEXT("t")) ||
           !J->HasTypedField<EJson::Number>(TEXT("gear")) || !J->HasTypedField<EJson::Number>(TEXT("rpm")) ||
           !Field(TEXT("t"),S,1.e11)||S<0||S<=T->MotionStamp||
           !Field(TEXT("gear"),X,1.)||X<0||(Id==TEXT("C172P")&&X!=1.)||
           !Field(TEXT("rpm"),Y,10000.)||Y<0) return false;
        if(T->LastMotion>=0.) T->Shaft=FMath::Fmod(T->Shaft+6.*T->Rpm*(Now-T->LastMotion),360.);
        T->ManualMotion=true; T->MotionStamp=S;
        T->Gear=X; T->Rpm=Y; T->LastMotion=Now;
        return true;
    }
    if((Kind==TEXT("lens") || Kind==TEXT("calibration")) && T->Relative)
        return ApplyLens(FCString::Atoi(*Id.Right(1)),J,Kind==TEXT("calibration"));
    return ConsumePoses(J,false,Now);
}

bool AOpticsFeed::ConsumePoses(const TSharedPtr<FJsonObject>& Input,bool Group,double Now) {
    double S;
    if(!Input->HasTypedField<EJson::Number>(TEXT("t"))||!Input->TryGetNumberField(TEXT("t"),S)||
       !FMath::IsFinite(S)||S<0||S>1.e11) return false;
    struct FPendingPose { FOpticsTrack* Target; FOpticsSample Sample; };
    TArray<FPendingPose,TInlineAllocator<12>> Pending;
    auto Stage=[&](const TSharedPtr<FJsonObject>& Obj) {
        if(!Obj.IsValid()||Obj->Values.Num()!=(Group?8:9)) return false;
        FString Id,Kind;
        if(!Obj->HasTypedField<EJson::String>(TEXT("id"))||!Obj->TryGetStringField(TEXT("id"),Id)||
           !Obj->HasTypedField<EJson::String>(TEXT("kind"))||!Obj->TryGetStringField(TEXT("kind"),Kind)) return false;
        auto* T=Tracks.Find(Id);
        if(!T||Kind!=(T->Relative?TEXT("camera"):Id==TEXT("rig")?TEXT("rig"):TEXT("truth"))||
           S<=T->PoseStamp) return false;
        for(const auto& P:Pending) if(P.Target==T) return false;
        auto Number=[&](const TCHAR* Key,double& Value,double Limit) {
            return Obj->HasTypedField<EJson::Number>(Key)&&Obj->TryGetNumberField(Key,Value)
                &&FMath::IsFinite(Value)&&FMath::Abs(Value)<=Limit;
        };
        double H,P,R,X,Y,Z;
        if(!Number(TEXT("heading"),H,360)||!Number(TEXT("pitch"),P,90)||!Number(TEXT("roll"),R,180))
            return false;
        FOpticsSample A;
        A.Time=S;
        if(T->Relative) {
            if(!Number(TEXT("forward"),X,10)||!Number(TEXT("right"),Y,10)||!Number(TEXT("up"),Z,10)) return false;
            A.Location=FVector(X,Y,Z)*100;
            A.Rotation=FRotator(P,H,R).Quaternion();
        } else {
            if(!Number(TEXT("lon"),X,180)||!Number(TEXT("lat"),Y,90)||!Number(TEXT("h"),Z,30000)) return false;
            A.Location=Geo->TransformLongitudeLatitudeHeightPositionToUnreal(FVector(X,Y,Z));
            A.Rotation=Geo->TransformEastSouthUpRotatorToUnreal(FRotator(P,H-90,R),A.Location).Quaternion();
        }
        if(A.Location.ContainsNaN()||A.Rotation.ContainsNaN()) return false;
        Pending.Add(FPendingPose{T,A});
        return true;
    };
    if(Group) {
        const TArray<TSharedPtr<FJsonValue>>* Items=nullptr;
        if(S<=GroupStamp||Input->Values.Num()!=4||!Input->TryGetArrayField(TEXT("items"),Items)||
           !Items||Items->IsEmpty()||Items->Num()>12) return false;
        for(const auto& V:*Items)
            if(!V.IsValid()||V->Type!=EJson::Object||!Stage(V->AsObject())) return false;
        // All members passed. One sender clock keeps eyes and airframes in phase.
        if(GroupStamp<0||Now-GroupArrival>2.||S-GroupStamp>2.) GroupOffset=Now-S;
        else GroupOffset=FMath::Min(GroupOffset,Now-S);
        GroupArrival=Now;
        GroupStamp=S;
        GroupSize=Pending.Num();
        ++GroupCount;
    } else if(!Stage(Input)) return false;
    for(const auto& Item:Pending) {
        auto& T=*Item.Target;
        auto& Q=T.Samples;
        if(T.Grouped!=Group||Now-T.LastArrival>2.||S-T.PoseStamp>2.) Q.Reset();
        T.ClockOffset=Group?GroupOffset:Q.IsEmpty()?Now-S:FMath::Min(T.ClockOffset,Now-S);
        T.LastArrival=Now;
        T.PoseStamp=S;
        T.Grouped=Group;
        if(Q.Num()>=128) Q.RemoveAt(0,1,EAllowShrinking::No);
        Q.Add(Item.Sample);
    }
    return true;
}
void AOpticsFeed::Tick(float Dt) {
    Super::Tick(Dt);
    const double Now=FPlatformTime::Seconds();
    const double FrameClock=double(FPlatformTime::Cycles64())*FPlatformTime::GetSecondsPerCycle();
    ++LiveFrame;
    uint32 Size;
    TSharedPtr<FInternetAddr> Reply;
    TSharedPtr<FInternetAddr> Sender;
    for(int i=0;i<256&&Socket&&Socket->HasPendingData(Size);++i) {
        if(!Sender) Sender=ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->CreateInternetAddr();
        uint8 Buf[4097]; int32 N=0;
        // On Windows the readiness size may span multiple queued datagrams.
        // Read a sentinel byte beyond the packet limit and test this receive only.
        if(!Socket->RecvFrom(Buf,sizeof(Buf),N,*Sender)||N<=0||N>4096||std::memchr(Buf,0,N)) {
            ++Rejected;
            continue;
        }
        // A single loopback observer per tick. No subscription or reply to arbitrary hosts.
        if(N==12 && !FMemory::Memcmp(Buf,"KDAB/1 state",12)) {
            uint32 Ip=0;
            Sender->GetIp(Ip);
            if(!Reply && Ip==0x7f000001 && Sender->GetPort()>=1024) {
                Reply=Sender;
                Sender.Reset();
            }
            continue;
        }
        Buf[N]=0;
        if(Consume(UTF8_TO_TCHAR(Buf),Now)) {
            if(++Accepted==1) UE_LOG(LogTemp,Display,TEXT("Optics first update accepted"));
        } else ++Rejected;
    }
    UpdateCircuits(Now);
    for(auto& Pair:Tracks) {
        auto& T=Pair.Value;
        auto& Q=T.Samples;
        if(!Q.Num()) continue;
        const double At=Now-T.ClockOffset-DelaySeconds;
        while(Q.Num()>1&&Q[1].Time<=At) Q.RemoveAt(0,1,EAllowShrinking::No);
        auto Pose=Q[0];
        if(Q.Num()>1) {
            double F=FMath::Clamp((At-Pose.Time)/(Q[1].Time-Pose.Time),0.,1.);
            Pose.Location=FMath::Lerp(Pose.Location,Q[1].Location,F);
            Pose.Rotation=FQuat::Slerp(Pose.Rotation,Q[1].Rotation,F);
        }
        T.EvaluatedStamp=FMath::Clamp(At,Pose.Time,Q.Last().Time);
        if(!T.Relative&&Pair.Key!=TEXT("rig")) Pose.Rotation*=FRotator(0,180,0).Quaternion();
        for(auto Part:T.Parts) if(Part.IsValid()) {
            if(T.Relative) Part->GetRootComponent()->SetRelativeLocationAndRotation(Pose.Location,Pose.Rotation);
            else Part->SetActorLocationAndRotation(Pose.Location,Pose.Rotation);
        }
    }
    UpdateAirframes(Now);
    if(City.IsValid()) UpdateHybrid();
    // Keep traffic, Cesium loading, warmup and readback running. Only a
    // bounded offscreen lab with no sampling deadline may reuse its atlas.
    // Match TickStream's time check against the same tick timestamp.
    const bool NoSample=SampleOnly && FrameStream && Stable>=24 && !WeatherFrames &&
        !StreamTest && !Sequence && !QA && !ControlQA && !EvaluationHz && Now<NextStream &&
        (!MovingCapture || ((OnlyDirect || HaveBackground) && LoadedFrames>=24));
    if(NoSample) ++SkippedSensorDraws;
    else {
        ++SensorDraws;
        UpdateImaging(Now);
    }
    if(WeatherFrames>0) --WeatherFrames;
    if(FrameStream) TickStream(Now,FrameClock);
    if(LabSeconds>0) {
        if(!LabStarted && Stable>=24) LabStarted=Now;
        bool Expired=LabStarted ? Now-LabStarted>=LabSeconds : Now-Boot>90;
        if(LabParent && Now>=ParentCheck) {
            Expired|=!FPlatformProcess::IsApplicationRunning(LabParent);
            if(!CompletionMarker.IsEmpty() && IFileManager::Get().FileExists(*CompletionMarker)) {
                UE_LOG(LogTemp,Display,TEXT("Optics trial finished by local recorder"));
                Expired=true;
            }
            ParentCheck=Now+1.;
        }
        if(Expired) {
            UE_LOG(LogTemp,Display,TEXT("Optics bounded lab ending"));
            UE_LOG(LogTemp,Display,TEXT("Optics imaging ticks=%llu idle=%llu"),SensorDraws,SkippedSensorDraws);
            UE_LOG(LogTemp,Display,TEXT("Optics cube renders background=%u fleet=%u"),StaticDraws,DynamicDraws);
            LabSeconds=0;
            FPlatformMisc::RequestExit(false);
        }
    }
    if(Reply) {
        FString Text;
        if(DescribeFrame(Text)) {
            FTCHARToUTF8 Bytes(*Text);
            int32 Sent=0;
            if(Bytes.Length()<=16384) Socket->SendTo(reinterpret_cast<const uint8*>(Bytes.Get()),Bytes.Length(),Sent,*Reply);
        }
    }
    if(ControlQA) {
        if(!Ready&&Stable>=18) Ready=Now;
        const TCHAR* Names[]={TEXT("Paused"),TEXT("Haze"),TEXT("Restored"),TEXT("Override")};
        const int32 Stages[]={1,2,3,7};
        if(Ready && Atlas && !WeatherFrames && ControlShots<4 && Accepted==Stages[ControlShots]) {
            if(SaveAtlas(Names[ControlShots])) ++ControlShots;
        }
        if((Ready && Now-Ready>22.)||Now-Boot>90.) {
            UE_LOG(LogTemp,Display,TEXT("Optics control QA complete shots=%d"),ControlShots);
            ControlQA=false;
            FPlatformMisc::RequestExit(false);
        }
    }
    if(Sequence) {
        if(Stable>=18 && !WeatherFrames && PlatePending) UpdatePlate();
        else if(Stable>=18 && !WeatherFrames && FrameSchedule.IsValidIndex(Completed)) {
            if(!SaveFrame()) {
                UE_LOG(LogTemp,Error,TEXT("Optics frame export failed")); FPlatformMisc::RequestExit(false); return;
            }
            if(Completed==FrameSchedule.Num()) {
                UE_LOG(LogTemp,Display,TEXT("Optics sequence complete %d"),Completed);
                FPlatformMisc::RequestExit(false);
            }
        }
        if(Now-Boot>240) {
            UE_LOG(LogTemp,Error,TEXT("Optics sequence timeout"));
            FPlatformMisc::RequestExit(false);
        }
    }
    if(QA) CheckImaging(Now);
}
