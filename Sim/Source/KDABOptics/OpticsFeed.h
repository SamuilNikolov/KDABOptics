#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "GameFramework/HUD.h"
#include "OpticsFeed.generated.h"

struct FOpticsNoise {
    float Electrons=0,ReadNoise=0;
    uint32 Seed=0;
    bool Load(const TSharedPtr<class FJsonObject>& Item);
};
struct FOpticsExposure {
    double DurationMs=0;
    int32 Samples=1;
    FOpticsNoise Noise;
};
struct FSensorModel {
    int32 Projection=0, Fit=1;
    float Aspect=1.f;
    double FormatStamp=-1;
    // Keep the atlas stride stable. Each eye can read out a different
    // centered rectangle. Fit selects height, width, or diagonal diameter.
    int32 ActiveRows(int32 Width) const {
        return Aspect==1.f ? Width : 2*FMath::RoundToInt(.5f*Width/Aspect);
    }
    float GateRadius(int32 Width) const {
        const float H=float(ActiveRows(Width));
        return .5f*(Fit==0?H:Fit==1?float(Width):FMath::Sqrt(H*H+float(Width)*Width));
    }
    float FocalPixels(int32 Width) const {
        const float T=FMath::DegreesToRadians(.5f*Fov);
        if(RelativeFocal>0) return RelativeFocal*Width;
        const float Q=T*T;
        const float R=Projection==1?FMath::Tan(T):Projection==2?2*FMath::Sin(T*.5f):
            Projection==3?2*FMath::Tan(T*.5f):T*(1+Q*(K.X+Q*(K.Y+Q*(K.Z+Q*K.W))));
        return GateRadius(Width)/R;
    }
    FVector4f K=FVector4f(0,0,0,0);
    float Fov=190, EV=14, Cx=.5f, Cy=.5f, RelativeFocal=0;
    double LastUpdate=-1;
    FOpticsNoise Noise;
    double LastNoise=-1;
    FVector4f Response=FVector4f(0,0,0,0);
    double LastResponse=-1;
};
UCLASS()
class KDABOPTICS_API AOpticsHUD : public AHUD {
    GENERATED_BODY()
public:
    TWeakObjectPtr<class AOpticsFeed> Source;
    void DrawHUD() override;
};

struct FOpticsSample {
    double Time;
    FVector Location;
    FQuat Rotation;
};
struct FOpticsJoint {
    TWeakObjectPtr<class UStaticMeshComponent> Component;
    FVector Pivot;
    FString Role;
};
struct FOpticsTrack {
    TArray<TWeakObjectPtr<AActor>> Parts;
    TArray<FOpticsSample> Samples;
    double LastArrival = -1;
    double ClockOffset = 0;
    double PoseStamp = -1, EvaluatedStamp = -1;
    bool Grouped = false;
    bool Relative = false;
    TArray<double> Circuit;
    double Offset=0;
    TArray<FOpticsJoint> Joints;
    double Period=0, Lift=0, Final=0, Touch=0;
    double Gear=1, Shaft=0, Rpm=0, LastMotion=-1, MotionStamp=-1;
    bool ManualMotion=false;
};
UCLASS()
class KDABOPTICS_API AOpticsFeed : public AActor {
    GENERATED_BODY()
public:
    AOpticsFeed();
    UFUNCTION(BlueprintCallable, Category="Optics")
    void AdvancePreview(class ACesium3DTileset* Site, FVector Eye, bool RegisterViews);
    UFUNCTION(BlueprintCallable, Category="Optics")
    bool PrepareScenicSite(class ACesium3DTileset* Site, bool WithParking);
    UFUNCTION(BlueprintCallable, Category="Optics")
    bool PoseAirframe(AActor* Plane, const FString& Id, double Gear, double PhaseDegrees);
    UPROPERTY(EditAnywhere, Category="Optics") int32 Port = 49008;
    UPROPERTY(EditAnywhere, Category="Optics",meta=(ClampMin="0",ClampMax="1")) double DelaySeconds = 0.12;
    UPROPERTY(VisibleAnywhere, Category="Optics") int32 Accepted = 0;
    UPROPERTY(VisibleAnywhere, Category="Optics") int32 Rejected = 0;
    UPROPERTY(Transient,BlueprintReadOnly,Category="Optics") TObjectPtr<class UTextureRenderTarget2D> Atlas;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(ClampMin="256",ClampMax="2048")) int32 Edge = 768;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(ClampMin="256",ClampMax="2048")) int32 CubeSize = 768;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(ClampMin="1",ClampMax="4")) int32 PixelGrid = 1;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(ClampMin="0",ClampMax="6")) int32 Display = 0;
    UPROPERTY(EditAnywhere,Category="Optics") bool AutoReplay = true;
    UPROPERTY(EditAnywhere,Category="Optics") bool EnableFrameStream = false;
    UPROPERTY(EditAnywhere,Category="Optics") bool AirlinePaint = false;
    UPROPERTY(EditAnywhere,Category="Optics") bool EnhancedScenery = false;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(EditCondition="EnhancedScenery")) bool ParkedAircraft = true;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(ClampMin="1",ClampMax="90")) int32 StreamHz=20;
    UPROPERTY(EditAnywhere,Category="Optics",meta=(ClampMin="0",ClampMax="16")) double Rate = 3;
    UPROPERTY(VisibleAnywhere,Category="Optics") double Playhead = 0;
    void BeginPlay() override;
    void Tick(float Dt) override;
    void EndPlay(const EEndPlayReason::Type Reason) override;
private:
    UPROPERTY(Transient) TObjectPtr<class USceneCaptureComponentCube> Capture;
    UPROPERTY(Transient) TObjectPtr<class USceneCaptureComponentCube> MovingCapture;
    UPROPERTY(Transient) TObjectPtr<class USceneCaptureComponent2D> DirectCapture;
    UPROPERTY(Transient) TObjectPtr<class USceneCaptureComponent2D> DetailSky;
    UPROPERTY(Transient) TObjectPtr<class USceneCaptureComponent2D> DetailFleet;
    int32 FleetScale=1;
    UPROPERTY(Transient) TArray<TObjectPtr<class UTextureRenderTarget2D>> DetailPlates;
    struct FDetailKey {
        FVector Eye=FVector::ZeroVector;
        FQuat Rotation=FQuat::Identity;
        double Weather=-1,Cloud=-1;
        float Fov=0;
    };
    FDetailKey PlateKeys[6];
    bool PlanarRing=false;
    int32 DetailSlot(int32 I) const;
    void SetFleetLights(struct FOpticalView& ViewData);
    void ProjectDetailCached(int32 Slot,AActor* Camera,const struct FOpticalView& View,float FOV,float Tan);
    bool DirectView(int32 I) const {return DirectCapture!=nullptr && Sensors[I].Fov<=(PlanarRing?145.f:80.f);}
    bool HaveBackground=false;
    // One static HDR + depth cube per distinct optical center. Allocate on first use.
    UPROPERTY(Transient) TArray<TObjectPtr<class UTextureRenderTargetCube>> StaticCubes;
    FVector CubeOrigins[6]{};
    uint32 CubeValid=0;
    uint32 StaticDraws=0,DynamicDraws=0;
    bool MultiCube=false,OnlyDirect=false;
    int32 StaticSlot(int32 I) const;
    bool StaticCurrent(int32 I,const FVector& Eye) const;
    int32 LoadedFrames=0;
    FSensorModel Sensors[6];
    TWeakObjectPtr<AActor> Eyes[6];
    TWeakObjectPtr<class ACesiumCameraManager> Manager;
    TWeakObjectPtr<class ACesium3DTileset> Terrain;
    TWeakObjectPtr<class ACesium3DTileset> City;
    TWeakObjectPtr<class ACesiumCreditSystem> CityCredits;
    FDelegateHandle CityFailure;
    bool BeginHybrid();
    void UpdateHybrid();
    void DescribeHybrid(TSharedRef<class FJsonObject> Frame) const;
    int32 CityVisible=0;
    int32 CityLast=-1;
    FString CityAttribution;
    double LastCityCheck=-1.;
    double LastCityRefresh=-1.;
    bool HybridReady=false;
    bool SteadySite=false;
    bool SiteSettled=false;
    FVector SiteAnchor=FVector::ZeroVector;
    double SiteSince=-1.;
    int32 ScenicCount=0;
    bool ScenicActive=false;
    UPROPERTY(Transient) TArray<TObjectPtr<class UProceduralMeshComponent>> WindFabric;
    double WindYaw=0.;
    bool MakeWindFabric(const FString& Folder);
    void AdvanceWindFabric(double T,bool Create);
    void RouteWindFabric(class USceneCaptureComponent* Scene,bool Moving);
    TArray<int32> ViewIds;
    bool QA=false, ControlQA=false;
    int32 LiveFrame=0, ControlShots=0;
    double Boot=0, Ready=0;
    int32 Completed=0, Stable=0;
    TArray<double> FrameTimes;
    bool Sequence=false,ReplayRunning=false;
    double ReplayCommand=-1,ReplayHz=0,PreviousTick=-1;
    int32 EvaluationHz=0;
    bool MatchNoiseClock=false;
    TWeakObjectPtr<class UDirectionalLightComponent> Sun;
    TWeakObjectPtr<class USkyLightComponent> Fill;
    TWeakObjectPtr<class UExponentialHeightFogComponent> Haze;
    UPROPERTY(Transient) TObjectPtr<class UVolumetricCloudComponent> Clouds;
    UPROPERTY(Transient) TObjectPtr<class UMaterialInstanceDynamic> CloudMaterial;
    FVector4f CloudBands[3],CloudForms[3];
    TArray<TSharedPtr<class FJsonValue>> ActiveDecks;
    bool ApplyDecks(const TSharedPtr<class FJsonObject>& Inputs,double Stamp);
    double CloudStamp=-1,CloudCover=0,CloudDensity=1,CloudBaseM=1500,CloudDepthM=1800;
    int32 CloudStudy=0;
    float NoiseFactor=1.f,LayoutFactor=1.f;
    bool ApplyLens(int32 Index,const TSharedPtr<class FJsonObject>& J,bool Intrinsics,FSensorModel* Staged=nullptr);
    bool ConsumeLayout(const TSharedPtr<FJsonObject>& J,double Now);
    double LayoutStamp=-1;
    bool ApplyClouds(const TSharedPtr<class FJsonObject>& Inputs);
    double WeatherStamp=-1;
    double PrecipStamp=-1;
    FVector4f Precip=FVector4f(0,0,0,0);
    float WeatherLight=65000.f;
    float SurfaceWetness=0.f, ShimmerMicroradians=0.f;
    bool DriftClouds=false;
    bool DiffuseWeather=false;
    float Diffusion=0.f,DropMS=0.f;
    float SensorShoulder=0.f;
    float VeilFraction=0.f;
    float DiskStops=0.f;
    float InsetDetail=0.f;
    bool SolarAirframe=false;
    int32 DarkFanSections=0;
    FString DiamondPaint;
    bool IntegrateSun=false;
    uint32 ShadowModeFor(int32 Index) const {
        return SolarAirframe ? (IntegrateSun && DirectView(Index) ? 2u : 1u) : 0u;
    }
    int32 FleetCubeWidth=0;
    void UpdateCloudLight();
    double DriftEpoch=-1.;
    FVector2D CloudShift=FVector2D::ZeroVector;
    bool ResolveCables=false;
    bool ParallaxRequested=false;
    bool ParallaxActive=false;
    bool FleetReference(FVector& CommonCM) const;
    float CurrentWetness() const {return SurfaceWetness<0.f?Precip.X:SurfaceWetness;}
    int32 WeatherFrames=0;
    bool ApplyWeather(const TSharedPtr<class FJsonObject>& Inputs);
    void RecordWeather(TSharedRef<class FJsonObject> Frame) const;
    TArray<double> FrameSchedule;
    TArray<FOpticsExposure> ExposureSchedule;
    FOpticsExposure Exposure;
    double LiveShutterMs=0.;
    double FleetReadoutMs=0.;
    int32 RequestedSteps=1, LiveSteps=1, SampleSync=0;
    UPROPERTY(Transient) TObjectPtr<class UTextureRenderTarget2D> PreviousLight;
    FString CenterRecord;
    int32 ExposureStep=0;
    bool LoadExposures(const TSharedPtr<class FJsonObject>& Job);
    FOpticsNoise NoiseFor(int32 Index) const;
    FString SequenceDir=TEXT("Sequence");
    bool PlatePending=false, PlateHidden=false;
    void UpdatePlate();
    bool LoadCircuits();
    bool LoadSchedule();
    void UpdateCircuits(double Now);
    void PlaceCircuitFleet();
    bool CanIntegrateFleet() const;
    void UpdateAirframes(double Now);
    bool FitSections(AActor* Plane, const FString& Id, FOpticsTrack& T);
    void MoveSections(FOpticsTrack& T);
    bool SaveFrame();
    bool DescribeFrame(FString& Text,bool IncludeTruth=true) const;
    TSharedPtr<class FOpticalStream,ESPMode::ThreadSafe> FrameStream;
    bool StreamTest=false, StreamTruth=false;
    uint32 LabParent=0;
    FString CompletionMarker;
    double LabSeconds=0,LabStarted=0,ParentCheck=0;
    double NextStream=0;
    bool SampleOnly=false;
    int32 ActiveSensors=6;
    uint64 SkippedSensorDraws=0, SensorDraws=0;
    void TickStream(double Now,double FrameClock);
    void StartImaging();
    void UpdateImaging(double Now);
    void CheckImaging(double Now);
    bool SaveAtlas(const FString& Name);
    bool LoadCalibration();
    TWeakObjectPtr<class ACesiumGeoreference> Geo;
    TMap<FString,FOpticsTrack> Tracks;
    class FSocket* Socket = nullptr;
    double GroupStamp=-1, GroupOffset=0, GroupArrival=-1;
    int32 GroupCount=0, GroupSize=0;
    bool ConsumePoses(const TSharedPtr<FJsonObject>& Input,bool Group,double Now);
    bool Consume(const FString& Payload, double Now);
};
