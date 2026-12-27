#include "OpticsFeed.h"
#include "ProjectLens.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "OpticalStream.h"
#include "Cesium3DTileset.h"
#include "CesiumCameraManager.h"
#include "Components/SceneCaptureComponentCube.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/Canvas.h"
#include "Camera/CameraComponent.h"
#include "Engine/TextureRenderTargetCube.h"
#include "Engine/TextureRenderTarget2D.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "InputCoreTypes.h"
#include "ImageUtils.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "UnrealClient.h"
#include "HAL/IConsoleManager.h"
#include "RenderCommandFence.h"

static float RadiusAt(float T,const FVector4f& K) {
    float Q=T*T;
    return T*(1+Q*(K.X+Q*(K.Y+Q*(K.Z+Q*K.W))));
}
bool AOpticsFeed::LoadCalibration() {
    FString Text;
    TSharedPtr<FJsonObject> Json;
    if(!FFileHelper::LoadFileToString(Text,*(FPaths::ProjectDir()/TEXT("../Data/rig.json"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Json)||!Json.IsValid()) return false;
    const auto& Cameras=Json->GetArrayField(TEXT("cameras"));
    if(Cameras.Num()!=6) return false;
    for(int32 I=0;I<6;++I) {
        const auto& C=Cameras[I]->AsObject();
        FString Name=FString::Printf(TEXT("cam%d"),I);
        if(!C.IsValid() || C->GetStringField(TEXT("id"))!=Name) return false;
        auto* Track=Tracks.Find(Name);
        if(!Track||Track->Parts.Num()!=1||!Track->Parts[0].IsValid()) return false;
        Eyes[I]=Track->Parts[0];
        const auto& Size=C->GetArrayField(TEXT("size"));
        const auto& P=C->GetArrayField(TEXT("principal_px"));
        const auto& K=C->GetArrayField(TEXT("k"));
        if(Size.Num()!=2 || P.Num()!=2 || K.Num()!=4 || Size[0]->AsNumber()!=Size[1]->AsNumber()) return false;
        const float W=Size[0]->AsNumber();
        if(W<16) return false;
        auto& S=Sensors[I];
        S.Cx=(P[0]->AsNumber()+.5)/W;
        S.Cy=(P[1]->AsNumber()+.5)/W;
        S.Fov=C->GetNumberField(TEXT("fov"));
        if(S.Fov<30||S.Fov>240) return false;
        if(C->HasField(TEXT("focal_px"))) S.RelativeFocal=C->GetNumberField(TEXT("focal_px"))/W;
        if(C->HasField(TEXT("ev"))) S.EV=C->GetNumberField(TEXT("ev"));
        for(int32 J=0;J<4;++J) S.K[J]=K[J]->AsNumber();
        float Last=0;
        for(int32 J=1;J<=1024;++J) {
            float Next=RadiusAt(FMath::DegreesToRadians(S.Fov*.5f)*J/1024,S.K);
            if(!FMath::IsFinite(Next)||Next<=Last) return false;
            Last=Next;
        }
    }
    return true;
}

void AOpticsFeed::StartImaging() {
    Boot=FPlatformTime::Seconds();
    const TCHAR* Args=FCommandLine::Get();
    QA=FParse::Param(Args,TEXT("OpticsQA"));
    if(!FApp::CanEverRender() || FParse::Param(Args,TEXT("NoOptics"))) return;
    if(!LoadCalibration()) {
        UE_LOG(LogTemp,Error,TEXT("Optics invalid rig calibration or camera hierarchy")); return;
    }
    FParse::Value(Args,TEXT("OpticsEdge="),Edge);
    FParse::Value(Args,TEXT("OpticsCube="),CubeSize);
    FParse::Value(Args,TEXT("OpticsGrid="),PixelGrid);
    FParse::Value(Args,TEXT("OpticsWet="),SurfaceWetness);
    FParse::Value(Args,TEXT("OpticsShimmer="),ShimmerMicroradians);
    DriftClouds=FParse::Param(Args,TEXT("OpticsDrift"));
    DiffuseWeather=FParse::Param(Args,TEXT("OpticsDiffuse"));
    FParse::Value(Args,TEXT("OpticsDropMS="),DropMS);
    DropMS=FMath::Clamp(DropMS,0.f,6.f);
    FParse::Value(Args,TEXT("OpticsShoulder="),SensorShoulder);
    SensorShoulder=FMath::Clamp(SensorShoulder,0.f,1.f);
    FParse::Value(Args,TEXT("OpticsVeil="),VeilFraction);
    VeilFraction=FMath::Clamp(VeilFraction,0.f,.025f);
    FParse::Value(Args,TEXT("OpticsDiskEV="),DiskStops);
    DiskStops=FMath::Clamp(DiskStops,0.f,8.f);
    FParse::Value(Args,TEXT("OpticsInset="),InsetDetail);
    InsetDetail=FMath::Clamp(InsetDetail,0.f,1.5f);
    SolarAirframe=FParse::Param(Args,TEXT("OpticsSolar")) && FParse::Param(Args,TEXT("OpticsContact"));
    IntegrateSun=FParse::Param(Args,TEXT("OpticsIntegratedSun"));
    SurfaceWetness=FMath::Clamp(SurfaceWetness,-1.f,1.f);
    ShimmerMicroradians=FMath::Clamp(ShimmerMicroradians,0.f,140.f);
    PixelGrid=FMath::Clamp(PixelGrid,1,4);
    FParse::Value(Args,TEXT("OpticsView="),Display);
    // Validate before creating any resource. A UHD six-cell target would
    // spend 562.5 MiB on unused pixels, before staging or temporal history.
    const bool SingleUHD=FParse::Param(Args,TEXT("OpticsSingleUHD"));
    if(SingleUHD || Edge==3840) {
        int32 Active=0,Slots=0,Steps=0;
        FParse::Value(Args,TEXT("OpticsActive="),Active);
        FParse::Value(Args,TEXT("OpticsPlates="),Slots);
        FParse::Value(Args,TEXT("OpticsTemporal="),Steps);
        if(!SingleUHD || Edge!=3840 || CubeSize!=1120 || Active!=1 || Slots!=1 || Steps!=1 ||
           EvaluationHz!=30 || !MatchNoiseClock || !SampleOnly || QA || StreamTest ||
           FParse::Param(Args,TEXT("OpticsSequence")) || FParse::Param(Args,TEXT("OpticsControlQA")) ||
           FParse::Param(Args,TEXT("OpticsHybrid")) || !FParse::Param(Args,TEXT("OpticsCropTransfer")) ||
           !FParse::Param(Args,TEXT("OpticsLayered")) || !FParse::Param(Args,TEXT("OpticsDetail")) ||
           !FParse::Param(Args,TEXT("OpticsCacheDetail")) || !FParse::Param(Args,TEXT("OpticsDense")) ||
           !FParse::Param(Args,TEXT("OpticsFleetAA"))) {
            UE_LOG(LogTemp,Error,TEXT("Optics UHD requires the single-eye offline stepped capture profile"));
            return;
        }
    } else Edge=FMath::Clamp(Edge,256,2048);
    CubeSize=FMath::Clamp(CubeSize,256,2048);
    Display=FMath::Clamp(Display,0,6);
    const bool Layered=FParse::Param(Args,TEXT("OpticsLayered"))&&!FParse::Param(Args,TEXT("OpticsSequence"))&&CubeSize<=1536;
    auto* Cube=NewObject<UTextureRenderTargetCube>(this);
    Cube->Init(CubeSize,Layered?PF_A32B32G32R32F:PF_FloatRGBA);
    Cube->UpdateResourceImmediate(true);
    Capture=NewObject<USceneCaptureComponentCube>(this);
    Capture->bCaptureEveryFrame=false;
    Capture->bCaptureOnMovement=false;
    Capture->bCaptureRotation=false;
    Capture->CaptureSource=Layered?SCS_SceneColorSceneDepth:SCS_SceneColorHDR;
    Capture->TextureTarget=Cube;
    MultiCube=Layered && !QA && FParse::Param(Args,TEXT("OpticsMultiCube"));
    ParallaxRequested=MultiCube && FParse::Param(Args,TEXT("OpticsParallax"));
    FleetCubeWidth=CubeSize;
    if(MultiCube && !ParallaxRequested) {
        int32 RequestedWidth=0;
        FParse::Value(Args,TEXT("OpticsFleetCube="),RequestedWidth);
        if(RequestedWidth>=512 && RequestedWidth<=CubeSize) FleetCubeWidth=RequestedWidth;
    }
    StaticCubes.SetNum(MultiCube?6:1);
    StaticCubes[0]=Cube;
    if(MultiCube) UE_LOG(LogTemp,Display,TEXT("Optics separate cube plates enabled"));
    Capture->SetWorldLocation(Eyes[0]->GetActorLocation());
    Capture->RegisterComponent();
    // Optional live configuration. A narrow FOV would otherwise be restricted
    // to the small number of texels subtended by that angle on the common cube.
    // A compact rig needs a separate origin for each lens. Use one wider
    // perspective per eye only when explicitly requested. Cameras retuned
    // above the limit fall back to their own full cube.
    PlanarRing=FParse::Param(Args,TEXT("OpticsPlanar"));
    if((PlanarRing || FParse::Param(Args,TEXT("OpticsDetail")))&&!FParse::Param(Args,TEXT("OpticsSequence"))&&!QA) {
        auto* Target=NewObject<UTextureRenderTarget2D>(this);
        Target->InitCustomFormat(CubeSize,CubeSize,PF_FloatRGBA,true);
        Target->UpdateResourceImmediate(true);
        DirectCapture=NewObject<USceneCaptureComponent2D>(this);
        DirectCapture->bCaptureEveryFrame=false;
        DirectCapture->bCaptureOnMovement=false;
        DirectCapture->CaptureSource=SCS_SceneColorHDR;
        DirectCapture->TextureTarget=Target;
        DirectCapture->RegisterComponent();
        UE_LOG(LogTemp,Display,TEXT("Optics direct capture through %d degrees"),PlanarRing?145:80);
    }
    if(Layered) {
        auto* Mobile=NewObject<UTextureRenderTargetCube>(this);
        Mobile->Init(FleetCubeWidth,PF_A32B32G32R32F);
        Mobile->UpdateResourceImmediate(true);
        MovingCapture=NewObject<USceneCaptureComponentCube>(this);
        MovingCapture->bCaptureEveryFrame=false;
        MovingCapture->bCaptureOnMovement=false;
        MovingCapture->bCaptureRotation=false;
        MovingCapture->ShowFlags.SetCloud(false);
        MovingCapture->CaptureSource=SCS_SceneColorSceneDepth;
        MovingCapture->TextureTarget=Mobile;
        MovingCapture->PrimitiveRenderMode=ESceneCapturePrimitiveRenderMode::PRM_UseShowOnlyList;
        MovingCapture->RegisterComponent();
        RouteWindFabric(MovingCapture.Get(),true);
        for(auto& Pair:Tracks) if(!Pair.Value.Relative&&Pair.Key!=TEXT("rig"))
            for(auto A:Pair.Value.Parts) if(A.IsValid()) MovingCapture->ShowOnlyActorComponents(A.Get());
        UE_LOG(LogTemp,Display,TEXT("Optics layered preview enabled"));
        if(DirectCapture && (PlanarRing || FParse::Param(Args,TEXT("OpticsCacheDetail")))) {
            auto MakeBuffer=[this](int32 Multiple=1) {
                auto* Buffer=NewObject<UTextureRenderTarget2D>(this);
                Buffer->InitCustomFormat(CubeSize*Multiple,CubeSize*Multiple,PF_A32B32G32R32F,true);
                Buffer->UpdateResourceImmediate(true);
                return Buffer;
            };
            // Every direct camera needs a cache slot. An uncached third
            // perspective lens otherwise forces city and cloud work per tick.
            int32 PlateCount=6;
            FParse::Value(Args,TEXT("OpticsPlates="),PlateCount);
            // Dense plates alone prefilter the static layer. For resolving
            // moving edges use a matching high-resolution mobile layer.
            const bool Dense=FParse::Param(Args,TEXT("OpticsDense")) && CubeSize<=1536 && PlateCount<=2;
            const int32 PlateScale=SingleUHD ? 4 : (Dense ? 2 : 1);
            for(int32 I=0;I<FMath::Clamp(PlateCount,1,6);++I) DetailPlates.Add(MakeBuffer(PlateScale));
            DetailSky=NewObject<USceneCaptureComponent2D>(this);
            DetailFleet=NewObject<USceneCaptureComponent2D>(this);
            DetailSky->TextureTarget=DetailPlates[0];
            FleetScale=FParse::Param(Args,TEXT("OpticsFleetAA")) ? PlateScale:1;
            DetailFleet->TextureTarget=MakeBuffer(FleetScale);
            DetailFleet->ShowFlags.SetCloud(false);
            DetailFleet->PrimitiveRenderMode=ESceneCapturePrimitiveRenderMode::PRM_UseShowOnlyList;
            RouteWindFabric(DetailFleet.Get(),true);
            RouteWindFabric(DetailSky.Get(),false);
            for(auto& P:Tracks) if(!P.Value.Relative && P.Key!=TEXT("rig"))
                for(auto A:P.Value.Parts) if(A.IsValid()) {
                    DetailSky->HideActorComponents(A.Get());
                    DetailFleet->ShowOnlyActorComponents(A.Get());
                }
            for(auto* C:{DetailSky.Get(),DetailFleet.Get()}) {
                C->bCaptureEveryFrame=false;
                C->bCaptureOnMovement=false;
                C->CaptureSource=SCS_SceneColorSceneDepth;
                C->RegisterComponent();
            }
            UE_LOG(LogTemp,Display,TEXT("Optics %d cached direct views available"),DetailPlates.Num());
        }
    }
    Atlas=NewObject<UTextureRenderTarget2D>(this);
    Atlas->bCanCreateUAV=true;
    Atlas->InitCustomFormat(SingleUHD?Edge:3*Edge,SingleUHD?Edge:2*Edge,PF_FloatRGBA,true);
    Atlas->UpdateResourceImmediate(true);
    if(FParse::Param(Args,TEXT("RenderOffscreen")) && FParse::Param(Args,TEXT("OpticsStream")) && !QA) {
        FParse::Value(Args,TEXT("OpticsActive="),ActiveSensors);
        ActiveSensors=FMath::Clamp(ActiveSensors,1,6);
        if(ActiveSensors<6) UKismetRenderingLibrary::ClearRenderTarget2D(this,Atlas,FLinearColor::Black);
        if(DetailFleet && ActiveSensors<=2 && !FParse::Param(Args,TEXT("OpticsSequence"))) {
            FParse::Value(Args,TEXT("OpticsShutterMs="),LiveShutterMs);
            FParse::Value(Args,TEXT("OpticsTemporal="),RequestedSteps);
            FParse::Value(Args,TEXT("OpticsSampleSync="),SampleSync);
            double Scan=0.;
            FParse::Value(Args,TEXT("OpticsReadoutMs="),Scan);
            if(RequestedSteps==5 && LiveShutterMs>0. && FMath::Abs(Scan)<=LiveShutterMs*(2./3.))
                FleetReadoutMs=Scan;
            if(LiveShutterMs>0. && LiveShutterMs<=12. && (RequestedSteps==3 || RequestedSteps==5)) {
                PreviousLight=NewObject<UTextureRenderTarget2D>(this);
                PreviousLight->bCanCreateUAV=true;
                PreviousLight->InitCustomFormat(3*Edge,2*Edge,PF_FloatRGBA,true);
                PreviousLight->UpdateResourceImmediate(true);
            } else RequestedSteps=1;
        }
    }
    Manager=ACesiumCameraManager::GetDefaultCameraManager(this);
    if(auto* PC=GetWorld()->GetFirstPlayerController()) {
        // The square optical gate belongs to each sensor, not the entire operator monitor.
        if(auto* Monitor=Eyes[0]->FindComponentByClass<UCameraComponent>())
            Monitor->bConstrainAspectRatio=false;
        PC->bAutoManageActiveCameraTarget=false;
        PC->SetViewTarget(Eyes[0].Get());
        PC->ClientSetHUD(AOpticsHUD::StaticClass());
        if(auto* HUD=Cast<AOpticsHUD>(PC->GetHUD())) HUD->Source=this;
    }
    UE_LOG(LogTemp,Display,TEXT("Optics GPU cube=%d, %d active %dpx sensors, atlas=%dx%d"),
        CubeSize,ActiveSensors,Edge,Atlas->SizeX,Atlas->SizeY);
}

int32 AOpticsFeed::DetailSlot(int32 I) const {
    if(!DetailSky || !DirectView(I)) return INDEX_NONE;
    int32 Slot=0;
    for(int32 J=0;J<I;++J) if(DirectView(J)) ++Slot;
    return Slot<DetailPlates.Num()?Slot:INDEX_NONE;
}

bool AOpticsFeed::CanIntegrateFleet() const {
    if(RequestedSteps<=1 || !PreviousLight || Sequence || !ReplayRunning || ReplayHz<=0 ||
       Playhead<(LiveShutterMs+FMath::Abs(FleetReadoutMs))*.0005 || Precip.X>0 || Precip.Y>0 || Exposure.Samples>1) return false;
    for(int32 I=0;I<ActiveSensors;++I) if(DetailSlot(I)==INDEX_NONE) return false;
    for(const auto& Pair:Tracks) {
        const auto& T=Pair.Value;
        if(T.Relative || Pair.Key==TEXT("rig")) continue;
        // A live external pose never supplies future samples. Preserve that
        // pose exactly and revert the whole array to instantaneous exposure.
        if(T.ManualMotion || T.Circuit.IsEmpty() || !T.Samples.IsEmpty()) return false;
    }
    return true;
}

void AOpticsFeed::SetFleetLights(FOpticalView& ViewData) {
    ViewData.CasterCount=0;
    static const bool Contact=FParse::Param(FCommandLine::Get(),TEXT("OpticsContact"));
    static const bool Lamps=FParse::Param(FCommandLine::Get(),TEXT("OpticsLamps"));
    const bool Shadows=Contact && Sun.IsValid() && WeatherLight>500.f;
    if(Lamps) ViewData.LampClock=float(ReplayRunning?Playhead:ViewData.WeatherEye.W);
    if(Shadows || Lamps) {
        const FVector ToSun=Sun.IsValid()?-Sun->GetForwardVector():FVector::UpVector;
        const float Visibility=Shadows?FMath::Clamp((WeatherLight-500.f)/48000.f,0.f,1.f):0.f;
        ViewData.SunVector=FVector4f(FVector3f(ToSun),.60f*Visibility*(1.f-.88f*Diffusion));
        for(const auto& Pair:Tracks) {
            const auto& Track=Pair.Value;
            if((!Lamps && ToSun.Z<.08) || ViewData.CasterCount>=5) break;
            if(Track.Relative || !Track.Parts.Num() || !Track.Parts[0].IsValid()) continue;
            float Span,Length,Height;
            if(Pair.Key==TEXT("B739")) {Span=35.8f; Length=42.1f; Height=4.45f;}
            else if(Pair.Key==TEXT("A320neo")) {Span=35.8f; Length=37.57f; Height=4.15f;}
            else if(Pair.Key==TEXT("DA42")) {Span=13.55f; Length=8.56f; Height=1.18f;}
            else if(Pair.Key==TEXT("DA62")) {Span=14.6f; Length=9.2f; Height=1.22f;}
            else if(Pair.Key==TEXT("C172P")) {Span=10.9728f; Length=8.2042f; Height=1.64f;}
            else continue;
            const auto* Body=Track.Parts[0].Get();
            const FVector At=Body->GetActorLocation()*.01;
            if(!Lamps && At.Z-ViewData.WeatherEye.Z>Span*4.) continue;
            const uint32 K=ViewData.CasterCount++;
            ViewData.ShadowOrigin[K]=FVector4f(FVector3f(At+Height*Body->GetActorUpVector()),Height);
            ViewData.ShadowForward[K]=FVector4f(FVector3f(-Body->GetActorForwardVector()),Length);
            ViewData.ShadowRight[K]=FVector4f(FVector3f(-Body->GetActorRightVector()),Span);
        }
    }
}

void AOpticsFeed::ProjectDetailCached(int32 Slot,AActor* Camera,const FOpticalView& View,float FOV,float Tan) {
    TRACE_CPUPROFILER_EVENT_SCOPE(Optics_DetailLayers);
    const FVector Eye=Camera->GetActorLocation();
    const FQuat Q=Camera->GetActorQuat();
    auto& Key=PlateKeys[Slot];
    if(Key.Fov!=FOV || Key.Weather!=WeatherStamp || Key.Cloud!=CloudStamp ||
       !Key.Eye.Equals(Eye,.001) || !Key.Rotation.Equals(Q,1.e-9)) {
        TRACE_CPUPROFILER_EVENT_SCOPE(Optics_RebuildDetail);
        DetailSky->TextureTarget=DetailPlates[Slot];
        DetailSky->FOVAngle=FOV;
        DetailSky->SetWorldLocationAndRotation(Eye,Q);
        DetailSky->CaptureScene();
        Key={Eye,Q,WeatherStamp,CloudStamp,FOV};
        UE_LOG(LogTemp,Verbose,TEXT("Optics rebuilt direct plate %d"),Slot);
    }
    DetailFleet->FOVAngle=FOV;
    DetailFleet->SetWorldLocationAndRotation(Eye,Q);
    const double CenterTime=Playhead;
    FOpticalView SampleView=View;
    for(int32 Pass=0;Pass<LiveSteps;++Pass) {
        if(LiveSteps>1) {
            // Equal time bins. Evaluate the center last to restore pose and
            // propeller phase exactly before metadata and the next eye.
            const int32 Half=LiveSteps/2;
            const int32 Bin=Pass==LiveSteps-1 ? 0 : (Pass<Half ? Pass-Half : Pass-Half+1);
            const double Window=LiveShutterMs+FMath::Abs(FleetReadoutMs);
            Playhead=CenterTime+.001*Window*Bin/LiveSteps;
            // Signed time between first and last active row centers. Keep
            // the global capture timestamp and metadata at the middle row.
            SampleView.ReadoutFraction=float(FleetReadoutMs/Window);
            PlaceCircuitFleet();
            UpdateAirframes(PreviousTick);
            SetFleetLights(SampleView);
        }
        DetailFleet->CaptureScene();
        auto* Write=(Pass%2==0?Atlas.Get():PreviousLight.Get());
        auto* Last=(Pass%2==0?PreviousLight.Get():Atlas.Get());
        // Average HDR radiance before applying the optical response, sensor
        // noise and film curve once. Odd pass count ends on the public atlas.
        ProjectLens(Capture->TextureTarget->GameThread_GetRenderTargetResource(),
            Write->GameThread_GetRenderTargetResource(),Edge,{SampleView},nullptr,CubeSize*FleetScale,
            Pass>0?Last->GameThread_GetRenderTargetResource():nullptr,Pass,LiveSteps,
            DetailPlates[Slot]->GameThread_GetRenderTargetResource(),Tan,
            DetailFleet->TextureTarget->GameThread_GetRenderTargetResource());
        if(LiveSteps>1 && SampleSync>0) {
            // A following transform may otherwise supersede a sub-exposure
            // while the scene capture is still pending on the render thread.
            // Neither test mode waits for display presentation or GPU readback.
            FRenderCommandFence Boundary;
            Boundary.BeginFence(SampleSync==2 ? FRenderCommandFence::ESyncDepth::RHIThread :
                                                FRenderCommandFence::ESyncDepth::RenderThread);
            Boundary.Wait();
        }
    }
}

// The outer capture loop groups coincident sensors under the first camera.
// Match its slot selection even when only some of those lenses use a cube.
int32 AOpticsFeed::StaticSlot(int32 I) const {
    if(!MultiCube) return 0;
    const auto Eye=Eyes[I]->GetActorLocation();
    for(int32 J=0;J<I;++J) if(Eyes[J]->GetActorLocation().Equals(Eye,.001)) return J;
    return I;
}

bool AOpticsFeed::StaticCurrent(int32 I,const FVector& Eye) const {
    return HaveBackground && (CubeValid&(1u<<I)) && CubeOrigins[I].Equals(Eye,.001);
}

bool AOpticsFeed::FleetReference(FVector& CommonCM) const {
    if(!ParallaxRequested || !MovingCapture || ActiveSensors!=6 || Exposure.Samples>1 || !WindFabric.IsEmpty() ||
       Precip.X>0 || Precip.Y>0 || CurrentWetness()>0 || ResolveCables) return false;
    CommonCM=FVector::ZeroVector;
    for(int32 I=0;I<6;++I) {
        if(DirectView(I) || !Eyes[I].IsValid()) return false;
        CommonCM+=Eyes[I]->GetActorLocation()/6.;
    }
    double RadiusM=0;
    for(int32 I=0;I<6;++I)
        RadiusM=FMath::Max(RadiusM,(Eyes[I]->GetActorLocation()-CommonCM).Size()*.01);
    if(RadiusM>.1201 || RadiusM<.001) return false;
    FVector Unit[5];
    double Alpha[5];
    int32 Count=0;
    for(const auto& Pair:Tracks) {
        const auto& T=Pair.Value;
        if(T.Relative || Pair.Key==TEXT("rig")) continue;
        if(Count>=5 || !T.Parts.Num() || !T.Parts[0].IsValid()) return false;
        double R=0.;
        if(Pair.Key==TEXT("B739")) R=34.;
        else if(Pair.Key==TEXT("A320neo")) R=32.;
        else if(Pair.Key==TEXT("C172P")) R=10.;
        else if(Pair.Key==TEXT("DA42") || Pair.Key==TEXT("DA62")) R=12.;
        else return false;
        const FVector D=(T.Parts[0]->GetActorLocation()-CommonCM)*.01;
        const double Range=D.Size();
        // Perspective divide in a cube chart has a per-axis derivative
        // bounded by sqrt(6)/2 times the face size per radian.
        const double NearRange=Range-R-2.*RadiusM;
        if(NearRange<=0. || 1.225*RadiusM*CubeSize>=.48*NearRange) return false;
        Unit[Count]=D/Range;
        Alpha[Count]=FMath::Asin((R+2.*RadiusM)/Range);
        for(int32 J=0;J<Count;++J)
            if(FVector::DotProduct(Unit[Count],Unit[J])>=FMath::Cos(Alpha[Count]+Alpha[J])) return false;
        ++Count;
    }
    return Count==5;
}

void AOpticsFeed::UpdateImaging(double Now) {
    if(!Capture||!Atlas) return;
    if(!WindFabric.IsEmpty()) AdvanceWindFabric(ReplayRunning?Playhead:Now-Boot,false);
    for(auto& Eye:Eyes) if(!Eye.IsValid()) return;
    const FVector Anchor=Eyes[0]->GetActorLocation();
    if(Manager.IsValid()) for(int I=0;I<6;++I) {
        FCesiumCamera View(FVector2D(CubeSize,CubeSize),Anchor,
            FRotator(I<4?0:(I==4?90:-90),I<4?90*I:0,0),92);
        if(ViewIds.Num()<=I) ViewIds.Add(Manager->AddCamera(View));
        else Manager->UpdateCamera(ViewIds[I],View);
    }
    // With panoramic coverage Cesium can apply the tightest lens error to
    // the entire city. Refine the tree lines beyond the two departure axes
    // locally instead. Streaming hints only, never used as optical poses.
    if(City.IsValid() && Manager.IsValid() && DirectCapture && ViewIds.Num()==6) {
        const FVector FocusENU[]={{-2240,-414,125},{-1220,-84,148},{-690,133,155},{-491,-1070,138}};
        for(const auto& P:FocusENU) {
            const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
            FCesiumCamera Hint(FVector2D(1024,1024),Point,FRotator(-90,0,0),84);
            ViewIds.Add(Manager->AddCamera(Hint));
        }
        int32 Ridge=0;
        FParse::Value(FCommandLine::Get(),TEXT("OpticsRidge="),Ridge);
        if(Ridge==8 || Ridge==9) {
            // Angular sector at the south edge of the survey for the DA42
            // climb. Only guide the Cesium tile selector, never the sensor.
            const FVector South[]={{390,-1310,198},{52,-1360,198},
                {240,-1710,207},{-152,-1750,207},
                {645,-1260,195},{540,-1650,215},{360,-2040,225},
                {-26,-2090,225},{-430,-2120,225}};
            const int32 Count=Ridge==8?4:9;
            for(int32 N=0;N<Count;++N) {
                const FVector P=South[N];
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(1536,1536),Point,FRotator(-90,0,0),94)));
            }
        } else if(Ridge>=5 && Ridge<=7) {
            // Cover the A320 low-return corridor and the B739 treeline in
            // separate narrow patches. No change to the camera or world scale.
            const FVector Corridor[]={{-2550,-1040,144},{-2810,-1150,146},{-3090,-1270,152},
                {-3330,-1365,154},{-2180,-584,114},{-2440,-512,125},{-2680,-760,145}};
            const int32 Count=Ridge==5?4:7;
            const int32 Width=Ridge==7?1792:1280;
            for(int32 N=0;N<Count;++N) {
                const FVector P=Corridor[N];
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(Width,Width),Point,FRotator(-90,0,0),92)));
            }
        } else if(Ridge==3 || Ridge==4) {
            // The local lidar canopy covers most of the near 07L sightline.
            // Concentrate additional streaming on the uncovered western edge.
            const FVector West[]={{-2350,-905,150},{-2630,-1020,153},{-2940,-1160,160},
                {-2750,-860,145},{-2570,-610,145},{-2820,-695,150}};
            const int32 Count=Ridge==3?3:6;
            for(int32 N=0;N<Count;++N) {
                const FVector P=West[N];
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(1152,1152),Point,FRotator(-90,0,0),94)));
            }
        } else if(Ridge>0) {
            // Bounded streaming-only views at tall USGS returns and the
            // continuation of the 07L sightline beyond the local survey.
            const FVector Fringe[]={{-2085,-440,114},{-2242,-632,114},{-2204,-746,114},{-2290,-437,114},
                {-2505,-1055,162},{-2760,-1100,162},{-3010,-1198,162},{-3270,-1250,162}};
            const int32 Width=Ridge==2 ? 2560:1536;
            for(const auto& P:Fringe) {
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(Width,Width),Point,FRotator(-90,0,0),94)));
            }
        }
        // Extend the western canopy streaming coverage along the 254 degree
        // sightline. Capped nadir patches avoid applying telephoto LOD citywide.
        if(Ridge>=10 && Ridge<=12) {
            const FVector Rim[]={{-2440,-607,178},{-2750,-680,182},{-3060,-756,190},
                {-3380,-850,198},{-2645,-480,153},{-2995,-561,168}};
            const int32 Count=Ridge==10?3:(Ridge==11?4:6);
            for(int32 N=0;N<Count;++N) {
                const FVector P=Rim[N];
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(1536,1536),Point,FRotator(-90,0,0),94)));
            }
        }
        if(FParse::Param(FCommandLine::Get(),TEXT("OpticsHorizon"))) {
            // Small downward streaming views along the silhouettes sampled
            // by both departure lenses. No change to the optical camera.
            const FVector Hints[]={{-2300,-709,250},{-2720,-764,250},{-3170,-905,250},
                {-2550,-357,240},{-2890,-502,240},{-1160,-1580,210},{-1480,-1850,235},
                {-810,-1360,190},{-2120,-925,230}};
            for(const auto& P:Hints) {
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(1536,1536),Point,FRotator(-90,0,0),94)));
            }
        }
    }
    if(MovingCapture) {
        LoadedFrames=Terrain.IsValid()&&Terrain->GetLoadProgress()>=99.99f?FMath::Min(LoadedFrames+1,100):0;
        // Before publication keep the streaming cameras current. Issue
        // only a few priming captures as tiles and atmosphere converge.
        // Dynamic pose changes still invalidate individual plates immediately.
        if(!QA && !ControlQA && FrameStream && Stable<18 && Stable!=1 && Stable!=10) return;
        const bool FinalRefresh=(LoadedFrames==23 && WeatherFrames<=2)||WeatherFrames==2;
        if(LoadedFrames==0 || LoadedFrames==1 || LoadedFrames==10 || LoadedFrames==18 || FinalRefresh) {
            if(FinalRefresh)
                UE_LOG(LogTemp,Display,TEXT("Optics final scenic refresh %.3fs since boot"),Now-Boot);
            HaveBackground=false;
            for(auto& K:PlateKeys) K.Fov=0;
        }
        if(!HaveBackground) CubeValid=0;
    }
    CloudShift=FVector2D::ZeroVector;
    if(Clouds && CloudCover>0 && ActiveDecks.IsEmpty() && MovingCapture) {
        // The preview keeps clouds in the cached scenery. Even when its
        // show flag is off in the fleet capture, a registered cloud proxy
        // can induce expensive sky passes. Keep it active on every refresh.
        // All-direct configurations may never populate the shared cube.
        bool Refresh=false;
        for(int32 I=0;I<ActiveSensors && !Refresh;++I) {
            const auto Eye=Eyes[I]->GetActorLocation();
            const int32 Slot=DetailSlot(I);
            if(Slot!=INDEX_NONE) {
                const auto& Key=PlateKeys[Slot];
                Refresh=Key.Fov!=Sensors[I].Fov+1.f || Key.Weather!=WeatherStamp || Key.Cloud!=CloudStamp
                    || !Key.Eye.Equals(Eye,.001) || !Key.Rotation.Equals(Eyes[I]->GetActorQuat(),1.e-9);
            } else Refresh=DirectView(I) || !StaticCurrent(StaticSlot(I),Eye);
        }
        if(Clouds->IsVisible()!=Refresh) Clouds->SetVisibility(Refresh);
        if(DriftClouds && !ParallaxRequested) {
            if(Refresh || DriftEpoch<0.) DriftEpoch=Now;
            const FVector2D Wind(Precip.Z,Precip.W);
            // Gently bound the flat-layer approximation for long sessions.
            const FVector2D Offset=Wind*((Now-DriftEpoch)/(CloudBaseM+CloudDepthM*.25));
            CloudShift=Offset/FMath::Sqrt(1.+Offset.SizeSquared()/.0625);
        }
    }
    // Each subframe has a separate render pass. Never read and write the same atlas.
    if(ExposureStep>0) Swap(Atlas,PreviousLight);
    LiveSteps=CanIntegrateFleet()?RequestedSteps:1;
    FVector CommonCM=FVector::ZeroVector;
    ParallaxActive=FleetReference(CommonCM);
    bool MobileReady=false;
    // Co-located lenses share all six faces. A displaced optical centre needs its own capture.
    uint32 Done=0;
    OnlyDirect=true;
    for(int I=0;I<ActiveSensors;++I) {
        if(Done&(1u<<I)) continue;
        FVector Origin=Eyes[I]->GetActorLocation();
        TArray<FOpticalView> Views;
        for(int J=I;J<ActiveSensors;++J) {
            auto* Camera=Eyes[J].Get();
            if(!Camera->GetActorLocation().Equals(Origin,0.001)) continue;
            Done|=(1u<<J);
            const auto& S=Sensors[J];
            float Theta=FMath::DegreesToRadians(S.Fov*.5f);
            float F=S.FocalPixels(Edge);
            const auto Noise=NoiseFor(J);
            FOpticalView ViewData{FVector3f(Camera->GetActorForwardVector()),FVector3f(Camera->GetActorRightVector()),
                FVector3f(Camera->GetActorUpVector()),S.K,S.Cx*Edge-.5f,S.Cy*Edge-.5f,Theta,F,FMath::Exp2(-S.EV),J,PixelGrid,
                Noise.Electrons,Noise.ReadNoise,Noise.Seed,S.Response};
            ViewData.Precip=Precip;
            if(ParallaxActive) ViewData.EyeDeltaCM=FVector4f(FVector3f(Origin-CommonCM),1.f);
            ViewData.Gate=FVector4f(float(S.Projection),.5f*S.ActiveRows(Edge),S.GateRadius(Edge),float(S.Fit));
            ViewData.WeatherEye=FVector4f(FVector3f(Origin*.01),float(Now-Boot));
            ViewData.ParticleLight=WeatherLight;
            ViewData.ParticleMS=DropMS;
            ViewData.SensorShoulder=SensorShoulder;
            ViewData.VeilFraction=VeilFraction;
            if(DiskStops>0.f && Sun.IsValid()) {
                ViewData.DiskBoost=FMath::Pow(2.f,DiskStops)-1.f;
                ViewData.SunVector=FVector4f(FVector3f(-Sun->GetForwardVector()),0.f);
            }
            ViewData.InsetDetail=InsetDetail;
            ViewData.SolarMode=ShadowModeFor(J);
            static const bool SupportPoles=FParse::Param(FCommandLine::Get(),TEXT("OpticsSupports"));
            ViewData.SupportDiameter=SupportPoles?.51f:0.f;
            if((!DirectView(J) || DetailSlot(J)!=INDEX_NONE) && !CloudShift.IsNearlyZero() && Sun.IsValid()) {
                ViewData.CloudOffset=FVector4f(float(CloudShift.X),float(CloudShift.Y),0.f,1.f);
                ViewData.SunVector=FVector4f(FVector3f(-Sun->GetForwardVector()),0.f);
            }
            ViewData.AirModel=FVector4f(CurrentWetness(),ShimmerMicroradians,Haze.IsValid()?Haze->FogDensity:0.f,ResolveCables?1.f:0.f);
            SetFleetLights(ViewData);
            if(!ActiveDecks.IsEmpty() && Sun.IsValid() && CloudCover>0.) {
                ViewData.BandCount=ActiveDecks.Num();
                ViewData.SunVector=FVector4f(FVector3f(-Sun->GetForwardVector()),ViewData.SunVector.W);
                const auto Tint=FLinearColor::MakeFromColorTemperature(Sun->bUseTemperature?Sun->Temperature:6500.f);
                const double Seconds=ReplayRunning?Playhead:Now-Boot;
                ViewData.CloudLight=FVector4f(Tint.R,Tint.G,Tint.B,float(Seconds));
                for(int32 K=0;K<ActiveDecks.Num();++K) {
                    ViewData.Bands[K]=CloudBands[K];
                    ViewData.Forms[K]=CloudForms[K];
                    if(CloudForms[K].Z>60.f) {
                        ViewData.Forms[K].Z=Precip.Z;
                        ViewData.Forms[K].W=Precip.W;
                    }
                }
            }
            if(DirectView(J)) {
                // One extra degree prevents the interpolation footprint clipping at the optical gate.
                DirectCapture->FOVAngle=S.Fov+1.f;
                const float Tan=FMath::Tan(FMath::DegreesToRadians(.5f*DirectCapture->FOVAngle));
                int32 Plate=DetailSlot(J);
                if(Plate!=INDEX_NONE) {
                    ProjectDetailCached(Plate,Camera,ViewData,DirectCapture->FOVAngle,Tan);
                    continue;
                }
                DirectCapture->SetWorldLocationAndRotation(Origin,Camera->GetActorQuat());
                DirectCapture->CaptureScene();
                ProjectLens(Capture->TextureTarget->GameThread_GetRenderTargetResource(),
                    Atlas->GameThread_GetRenderTargetResource(),Edge,{ViewData},nullptr,0,nullptr,0,1,
                    DirectCapture->TextureTarget->GameThread_GetRenderTargetResource(),Tan);
            } else Views.Add(ViewData);
        }
        if(Views.IsEmpty()) continue;
        OnlyDirect=false;
        const int32 CacheIndex=MultiCube?I:0;
        if(!StaticCubes[CacheIndex]) {
            auto* Background=NewObject<UTextureRenderTargetCube>(this);
            Background->Init(CubeSize,PF_A32B32G32R32F);
            Background->UpdateResourceImmediate(true);
            StaticCubes[CacheIndex]=Background;
        }
        Capture->TextureTarget=StaticCubes[CacheIndex];
        if(!MovingCapture || !StaticCurrent(CacheIndex,Origin)) {
            if(MovingCapture) {
                Capture->ClearHiddenComponents();
                RouteWindFabric(Capture.Get(),false);
                for(auto& P:Tracks) if(!P.Value.Relative && P.Key!=TEXT("rig"))
                    for(auto A:P.Value.Parts) if(A.IsValid()) Capture->HideActorComponents(A.Get());
            }
            Capture->SetWorldLocation(Origin);
            // UE 5.6 samples the wrong cloud buffers for tiled cube faces.
            // The renderer chooses the capture layout on the game thread.
            // Scope the separate passes to this capture, including in PIE.
            auto* Single=CloudCover>0 ? IConsoleManager::Get().FindConsoleVariable(TEXT("r.SceneCapture.CubeSinglePass")) : nullptr;
            const bool Restore=Single && Single->GetBool();
            if(Restore) Single->SetWithCurrentPriority(false);
            Capture->CaptureScene();
            if(Restore) Single->SetWithCurrentPriority(true);
            ++StaticDraws;
            CubeOrigins[CacheIndex]=Origin;
            CubeValid|=1u<<CacheIndex;
            HaveBackground=true;
        }
        FTextureRenderTargetResource* MobileResource=nullptr;
        if(MovingCapture&&!(QA && Completed==1)) {
            if(!ParallaxActive || !MobileReady) {
                MovingCapture->SetWorldLocation(ParallaxActive?CommonCM:Origin);
                MovingCapture->CaptureScene();
                ++DynamicDraws;
                MobileReady=true;
            }
            MobileResource=MovingCapture->TextureTarget->GameThread_GetRenderTargetResource();
        }
        ProjectLens(Capture->TextureTarget->GameThread_GetRenderTargetResource(),
            Atlas->GameThread_GetRenderTargetResource(),Edge,MoveTemp(Views),MobileResource,FleetCubeWidth,
            ExposureStep?PreviousLight->GameThread_GetRenderTargetResource():nullptr,ExposureStep,Exposure.Samples);
    }
}

void AOpticsFeed::TickStream(double Now,double FrameClock) {
    TRACE_CPUPROFILER_EVENT_SCOPE(Optics_LiveFrame);
    const bool Verify=StreamTest&&!Ready&&Stable>=32;
    FString Metadata;
    if(Stable>=24&&(EvaluationHz>0||Now>=NextStream||Verify)) {
        if(!DescribeFrame(Metadata,StreamTruth)) Metadata.Reset();
        const double Interval=1./StreamHz;
        NextStream=NextStream>0?NextStream+Interval:Now+Interval;
        if(NextStream<=Now) NextStream=Now+FMath::Fmod(NextStream-Now,Interval)+Interval;
    }
    SubmitOpticalFrame(FrameStream,Atlas->GameThread_GetRenderTargetResource(),LiveFrame,FrameClock,MoveTemp(Metadata));
    if(!StreamTest) return;
    if(Verify) {
        // One synchronous oracle only in the finite transport QA harness.
        if(SaveAtlas(TEXT("StreamReference"))) {
            Ready=FPlatformTime::Seconds();
            UE_LOG(LogTemp,Display,TEXT("Optics stream oracle frame=%d"),LiveFrame);
        }
    }
    if((Ready && Now-Ready>14.)||Now-Boot>90.) {
        UE_LOG(LogTemp,Display,TEXT("Optics stream QA end"));
        StreamTest=false;
        FPlatformMisc::RequestExit(false);
    }
}

void AOpticsHUD::DrawHUD() {
    Super::DrawHUD();
    if(!Source.IsValid()||!Source->Atlas||!Canvas) return;
    const FKey Keys[]={EKeys::Zero,EKeys::One,EKeys::Two,EKeys::Three,EKeys::Four,EKeys::Five,EKeys::Six};
    for(int I=0;I<7;++I) if(PlayerOwner->WasInputKeyJustPressed(Keys[I])) Source->Display=I;
    const int Slot=Source->Display-1;
    const float W=Canvas->SizeX, H=Canvas->SizeY;
    if(Source->Atlas->SizeX==Source->Atlas->SizeY) {
        const float Side=FMath::Min(W,H);
        DrawRect(FLinearColor::Black,0,0,W,H);
        DrawTexture(Source->Atlas,(W-Side)/2,(H-Side)/2,Side,Side,0,0,1,1,FLinearColor::White,BLEND_Opaque);
        return;
    }
    const float S=Slot<0?FMath::Min(W/3,H/2):FMath::Min(W,H);
    const float DX=Slot<0?3*S:S, DY=Slot<0?2*S:S;
    DrawRect(FLinearColor::Black,0,0,W,H);
    DrawTexture(Source->Atlas,(W-DX)/2,(H-DY)/2,DX,DY,Slot<0?0:(Slot%3)/3.f,Slot<0?0:(Slot/3)/2.f,
        Slot<0?1:1.f/3,Slot<0?1:.5f,FLinearColor::White,BLEND_Opaque);
}

bool AOpticsFeed::SaveAtlas(const FString& Name) {
    TArray<FColor> Pixels;
    FReadSurfaceDataFlags Flags(RCM_UNorm);
    Flags.SetLinearToGamma(true);
    if(!Atlas->GameThread_GetRenderTargetResource()->ReadPixels(Pixels,Flags)) return false;
    TArray64<uint8> Bytes;
    FImageUtils::PNGCompressImageArray(Atlas->SizeX,Atlas->SizeY,Pixels,Bytes);
    FString Dir=FPaths::ProjectSavedDir()/TEXT("Optics");
    IFileManager::Get().MakeDirectory(*Dir,true);
    return FFileHelper::SaveArrayToFile(Bytes,*(Dir/(Name+TEXT(".png"))));
}

// A separate still of the same static background for visibility diagnostics.
// Keep it outside the numbered frames. It is never fed to the image tracker.
void AOpticsFeed::UpdatePlate() {
    if(!PlateHidden) {
        for(auto& P:Tracks) if(!P.Value.Relative && P.Key!=TEXT("rig"))
            for(auto Actor:P.Value.Parts) if(Actor.IsValid()) Capture->HideActorComponents(Actor.Get());
        PlateHidden=true;
        return;
    }
    if(!SaveAtlas(SequenceDir/TEXT("Background"))) {
        UE_LOG(LogTemp,Error,TEXT("Optics plate export failed"));
        FPlatformMisc::RequestExit(false);
    }
    Capture->ClearHiddenComponents();
    PlatePending=false;
}

void AOpticsFeed::CheckImaging(double Now) {
    if(Now-Boot>40) {
        UE_LOG(LogTemp,Error,TEXT("Optics QA timeout, check rig, tiles and replay"));
        QA=false; FPlatformMisc::RequestExit(false); return;
    }
    if(!Atlas||!Terrain.IsValid()) return;
    if(Completed==0) {
        if(Terrain->GetLoadProgress()<99.99f) { Stable=0; return; }
        ++Stable;
        if(Stable==22) {
            const FString Path=FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()/TEXT("Optics"));
            IFileManager::Get().MakeDirectory(*Path,true);
            FScreenshotRequest::RequestScreenshot(Path/TEXT("Viewport.png"),false,false);
        }
        if(Stable<30||Now-Boot<2.) return;
        if(!SaveAtlas(TEXT("Reference"))) return;
        for(auto& P:Tracks) if(!P.Value.Relative && P.Key!=TEXT("rig"))
            for(auto Actor:P.Value.Parts) if(Actor.IsValid()) Capture->HideActorComponents(Actor.Get());
        ++Completed;
        return;
    }
    if(Completed==1) {
        if(!SaveAtlas(TEXT("Clean"))) return;
        Capture->ClearHiddenComponents();
        ++Completed;
        return;
    }
    if(Completed==2) {
        ++Completed; Ready=FPlatformTime::Seconds();
        UE_LOG(LogTemp,Display,TEXT("Optics reference saved. Ready for replay"));
        return;
    }
    if(Accepted>0) FrameTimes.Add(Now);
    if(Accepted<600||Now-Ready<4.8||FrameTimes.Num()<2) return;
    const int N=FrameTimes.Num()-1;
    const double Fps=N/(FrameTimes.Last()-FrameTimes[0]);
    TArray<double> Intervals;
    for(int I=1;I<=N;++I) Intervals.Add((FrameTimes[I]-FrameTimes[I-1])*1000.);
    Intervals.Sort();
    UE_LOG(LogTemp,Display,TEXT("Optics QA n=%d fps=%.3f median=%.3f p95=%.3f ms"),N,Fps,Intervals[N/2],Intervals[int32(.95*N)]);
    if(SaveAtlas(TEXT("Moved"))) UE_LOG(LogTemp,Display,TEXT("Optics replay saved"));
    QA=false;
    FPlatformMisc::RequestExit(false);
}
