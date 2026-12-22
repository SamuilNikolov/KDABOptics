#include "OpticsFeed.h"
#include "Cesium3DTileset.h"
#include "Algo/AllOf.h"
#include "CesiumGeoreference.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"

namespace {
TSharedPtr<FJsonObject> LoadFlightPlan(const FString& FileName) {
    FString Text;
    TSharedPtr<FJsonObject> Obj;
    if(!FFileHelper::LoadFileToString(Text,*(FPaths::ProjectDir()/TEXT("../Data")/FileName)) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Obj)) return nullptr;
    return Obj;
}
FVector ToENU(const FVector& P) { return FVector(P.X,-P.Y,P.Z); }
void WriteTriple(TSharedPtr<FJsonObject> Item,const FString& Key,const FVector& P) {
    TArray<TSharedPtr<FJsonValue>> Values;
    for(double Value:{P.X,P.Y,P.Z}) Values.Add(MakeShared<FJsonValueNumber>(Value));
    Item->SetArrayField(Key,Values);
}
}

bool AOpticsFeed::LoadCircuits() {
    auto Plan=LoadFlightPlan(TEXT("circuits.json"));
    if(!Plan.IsValid()||!Plan->HasField(TEXT("tracks"))) return false;
    const int32 Hz=Plan->GetIntegerField(TEXT("hz"));
    if(Hz<1||Hz>100) return false;
    const auto& Specs=Plan->GetObjectField(TEXT("tracks"));
    int32 Count=0;
    for(auto& Pair:Tracks) {
        if(Pair.Value.Relative||Pair.Key==TEXT("rig")) continue;
        if(!Specs->HasField(Pair.Key)||!Algo::AllOf(Pair.Key,[](TCHAR C){return FChar::IsAlnum(C);})) return false;
        const auto& Spec=Specs->GetObjectField(Pair.Key);
        const int32 Period=Spec->GetIntegerField(TEXT("period"));
        if(Period<2||Period>3600) return false;
        const FString Path=FPaths::ProjectDir()/TEXT("../Data/Circuits")/(Pair.Key+TEXT(".bin"));
        TArray<uint8> Bytes;
        const int32 Size=Period*Hz*6;
        if(!FFileHelper::LoadFileToArray(Bytes,*Path)||Bytes.Num()!=int32(Size*sizeof(double))) return false;
        auto& T=Pair.Value;
        T.Circuit.SetNumUninitialized(Size);
        FMemory::Memcpy(T.Circuit.GetData(),Bytes.GetData(),Bytes.Num());
        for(double Value:T.Circuit) if(!FMath::IsFinite(Value)||FMath::Abs(Value)>50000.) return false;
        T.Offset=Spec->GetNumberField(TEXT("offset"));
        T.Period=Period;
        const auto& Events=Spec->GetObjectField(TEXT("events"));
        T.Lift=Events->GetNumberField(TEXT("liftoff"));
        T.Final=Events->GetNumberField(TEXT("final"));
        T.Touch=Events->GetNumberField(TEXT("touchdown"));
        if(!(0<T.Lift && T.Lift+20<T.Final && T.Final<T.Touch && T.Touch+10<Period)) return false;
        if(!FMath::IsFinite(T.Offset)||T.Offset<0||T.Offset>=Period) return false;
        ++Count;
    }
    if(Count!=5) return false;
    ReplayHz=Hz;
    UE_LOG(LogTemp,Display,TEXT("Optics loaded %d local circuits at %d Hz"),Count,Hz);
    return true;
}

bool AOpticsFeed::LoadSchedule() {
    FString Study;
    if(FParse::Value(FCommandLine::Get(),TEXT("OpticsStudy="),Study)) {
        if(Study.IsEmpty()||Study.Len()>24||!Algo::AllOf(Study,[](TCHAR C){
            return (C>='a'&&C<='z')||FChar::IsDigit(C)||C=='_';
        })) return false;
        SequenceDir=TEXT("Sequence_")+Study;
        PlatePending=true;
    }
    const FString Config=Study.IsEmpty()?FString(TEXT("sequence.json")):FString(TEXT("Studies/"))+Study+TEXT(".json");
    auto Job=LoadFlightPlan(Config);
    if(!Job.IsValid()||!Job->HasField(TEXT("times"))||!Atlas||!Terrain.IsValid()) return false;
    if(Job->HasField(TEXT("weather"))&&(!Job->HasTypedField<EJson::Object>(TEXT("weather"))||
        !ApplyWeather(Job->GetObjectField(TEXT("weather"))))) return false;
    if(Job->HasField(TEXT("clouds"))&&(!Job->HasTypedField<EJson::Object>(TEXT("clouds"))||
        !ApplyClouds(Job->GetObjectField(TEXT("clouds"))))) return false;
    if(Job->GetIntegerField(TEXT("edge"))!=Edge || Job->GetIntegerField(TEXT("cube"))!=CubeSize) return false;
    if(Job->HasField(TEXT("grid")) && Job->GetIntegerField(TEXT("grid"))!=PixelGrid) return false;
    const auto& Times=Job->GetArrayField(TEXT("times"));
    if(Times.IsEmpty()||Times.Num()>192||int64(Times.Num())*6*Edge*Edge>400000000LL) return false;
    for(auto& T:Times) {
        double Value=0;
        if(!T->TryGetNumber(Value)||!FMath::IsFinite(Value)||Value<0||Value>1.e8) return false;
        FrameSchedule.Add(Value);
    }
    if(!LoadExposures(Job)) return false;
    IFileManager::Get().MakeDirectory(*(FPaths::ProjectSavedDir()/TEXT("Optics")/SequenceDir),true);
    UE_LOG(LogTemp,Display,TEXT("Optics offline frames scheduled %d"),Times.Num());
    return true;
}

void AOpticsFeed::UpdateCircuits(double Now) {
    if(!QA) {
        if(Terrain.IsValid()&&Terrain->GetLoadProgress()>=99.99f) Stable=FMath::Min(Stable+1,100);
        else Stable=0;
    }
    if(!ReplayRunning||ReplayHz<=0) return;
    if(Sequence) {
        if(!FrameSchedule.IsValidIndex(Completed)) return;
        Playhead=FrameSchedule[Completed];
        Exposure=FOpticsExposure();
        if(Stable>=18&&!WeatherFrames&&!PlatePending&&ExposureSchedule.IsValidIndex(Completed)) {
            Exposure=ExposureSchedule[Completed];
            Playhead+=.001*Exposure.DurationMs*(ExposureStep-Exposure.Samples/2)/Exposure.Samples;
        } else {
            ExposureStep=0;
            CenterRecord.Reset();
        }
    } else if(EvaluationHz>0) {
        // A seek command updates PreviousTick to Now. Its first frame must
        // be evaluated at the requested instant, with no implicit advance.
        if(Stable>=24 && PreviousTick>=0 && Now>PreviousTick) Playhead+=Rate/double(EvaluationHz);
    } else if(PreviousTick>=0&&Stable>=12) {
        // Keep the clock continuous across dropped render frames, excluding long startup hitches.
        Playhead+=Rate*FMath::Clamp(Now-PreviousTick,0.,.25);
    }
    PreviousTick=Now;
    PlaceCircuitFleet();
}

void AOpticsFeed::PlaceCircuitFleet() {
    for(auto& Pair:Tracks) {
        auto& T=Pair.Value;
        if(T.Circuit.IsEmpty()||!T.Samples.IsEmpty()) continue;
        const int32 N=T.Circuit.Num()/6;
        const double At=FMath::Fmod((Playhead+T.Offset)*ReplayHz,double(N));
        const int32 I=FMath::Clamp(FMath::FloorToInt(At),0,N-1);
        const auto* A=T.Circuit.GetData()+I*6;
        const auto* B=T.Circuit.GetData()+((I+1)%N)*6;
        auto Location=[](const double* Row){return FVector(Row[0],-Row[1],Row[2])*100;};
        auto Attitude=[](const double* Row){return FRotator(Row[4],Row[3]-90.,Row[5]).Quaternion();};
        const FVector Position=FMath::Lerp(Location(A),Location(B),At-I);
        const FQuat Orientation=FQuat::Slerp(Attitude(A),Attitude(B),At-I)*FRotator(0,180,0).Quaternion();
        for(auto Actor:T.Parts) if(Actor.IsValid()) Actor->SetActorLocationAndRotation(Position,Orientation);
    }
}

bool AOpticsFeed::SaveFrame() {
    // All exposure schedules use an odd number of subframes, so the central
    // aircraft pose is evaluated exactly at the time in the request.
    if(ExposureStep==Exposure.Samples/2 && !DescribeFrame(CenterRecord)) return false;
    if(++ExposureStep<Exposure.Samples) return true;
    ExposureStep=0;
    const FString Base=SequenceDir/FString::Printf(TEXT("%04d"),Completed);
    if(CenterRecord.IsEmpty()||!SaveAtlas(Base)) return false;
    const FString File=FPaths::ProjectSavedDir()/TEXT("Optics")/(Base+TEXT(".json"));
    if(!FFileHelper::SaveStringToFile(CenterRecord,*File,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return false;
    CenterRecord.Reset();
    ++Completed;
    return true;
}

bool AOpticsFeed::DescribeFrame(FString& Text,bool IncludeTruth) const {
    if(!Terrain.IsValid()||!Geo.IsValid()) return false;
    auto Record=MakeShared<FJsonObject>();
    RecordWeather(Record);
    if(City.IsValid()) DescribeHybrid(Record);
    Record->SetNumberField(TEXT("frame"),Sequence?Completed:LiveFrame);
    if(EvaluationHz>0) Record->SetNumberField(TEXT("step_hz"),EvaluationHz);
    if(!Sequence) {
        if(IncludeTruth&&FrameStream) {
            Record->SetNumberField(TEXT("stream_pid"),FPlatformProcess::GetCurrentProcessId());
            Record->SetNumberField(TEXT("stream_hz"),StreamHz);
        }
        if(IncludeTruth) {
            auto Poses=MakeShared<FJsonObject>();
            Poses->SetNumberField(TEXT("count"),GroupCount);
            Poses->SetNumberField(TEXT("size"),GroupSize);
            Poses->SetNumberField(TEXT("t"),GroupStamp);
            auto Applied=MakeShared<FJsonObject>();
            for(const auto& P:Tracks) if(!P.Value.Samples.IsEmpty())
                Applied->SetNumberField(P.Key,P.Value.EvaluatedStamp);
            Poses->SetObjectField(TEXT("applied_s"),Applied);
            Record->SetObjectField(TEXT("poses"),Poses);
        }
        // Independent frames carry only the common source time, never member data.
        double Common=-1;
        bool Coherent=true;
        for(const auto& P:Tracks) {
            const auto& Track=P.Value;
            if(Track.Relative||P.Key==TEXT("rig")) continue;
            if(!Track.Grouped||Track.Samples.IsEmpty()||
               (Common>=0 && Common!=Track.EvaluatedStamp)) {
                Coherent=false;
                break;
            }
            Common=Track.EvaluatedStamp;
        }
        if(Coherent && Common>=0) Record->SetNumberField(TEXT("pose_time_s"),Common);
        Record->SetNumberField(TEXT("accepted"),Accepted);
        Record->SetNumberField(TEXT("rejected"),Rejected);
        Record->SetNumberField(TEXT("rate"),ReplayRunning?Rate:0.);
        Record->SetBoolField(TEXT("running"),ReplayRunning);
        Record->SetBoolField(TEXT("settled"),Stable>=18 && !WeatherFrames);
        Record->SetNumberField(TEXT("seek_stamp"),ReplayCommand);
    }
    Record->SetNumberField(TEXT("time_s"),Playhead);
    Record->SetNumberField(TEXT("edge"),Edge);
    if(ActiveSensors<6) Record->SetNumberField(TEXT("active_sensors"),ActiveSensors);
    Record->SetNumberField(TEXT("cube"),CubeSize);
    Record->SetNumberField(TEXT("fleet_cube"),FleetCubeWidth);
    Record->SetNumberField(TEXT("grid"),PixelGrid);
    Record->SetNumberField(TEXT("shutter_ms"),LiveSteps>1?LiveShutterMs:Exposure.DurationMs);
    Record->SetNumberField(TEXT("shutter_samples"),LiveSteps>1?LiveSteps:Exposure.Samples);
    Record->SetNumberField(TEXT("fleet_readout_ms"),LiveSteps>1?FleetReadoutMs:0.);
    Record->SetNumberField(TEXT("sensor_shoulder"),SensorShoulder);
    Record->SetNumberField(TEXT("veil_fraction"),VeilFraction);
    Record->SetNumberField(TEXT("disk_ev"),DiskStops);
    Record->SetNumberField(TEXT("inset_detail"),InsetDetail);
    Record->SetBoolField(TEXT("solar_airframe"),SolarAirframe);
    Record->SetNumberField(TEXT("dark_fan_sections"),DarkFanSections);
    if(!DiamondPaint.IsEmpty()) Record->SetStringField(TEXT("diamond_paint"),DiamondPaint);
    Record->SetNumberField(TEXT("sample_sync"),SampleSync);
    if(LiveSteps>1) Record->SetStringField(TEXT("shutter_scope"),TEXT("fleet"));
    Record->SetNumberField(TEXT("loaded_percent"),Terrain->GetLoadProgress());
    auto Aircraft=MakeShared<FJsonObject>();
    if(IncludeTruth) for(const auto& Pair:Tracks) {
        if(Pair.Value.Relative || Pair.Key==TEXT("rig") || Pair.Value.Parts.IsEmpty()) continue;
        auto* Actor=Pair.Value.Parts[0].Get();
        if(!Actor) return false;
        auto Object=MakeShared<FJsonObject>();
        const auto& Track=Pair.Value;
        Object->SetNumberField(TEXT("moving_sections"),Track.Joints.Num());
        Object->SetNumberField(TEXT("gear"),Track.Gear);
        Object->SetNumberField(TEXT("shaft_deg"),Track.Shaft);
        Object->SetNumberField(TEXT("rpm"),Track.Rpm);
        Object->SetStringField(TEXT("animation_source"), Track.Joints.IsEmpty()?TEXT("fixed"):
            Track.ManualMotion?TEXT("manual"):ReplayRunning&&Track.Samples.IsEmpty()?TEXT("circuit"):TEXT("held"));
        if(!Sequence) Object->SetStringField(TEXT("source"),Pair.Value.Samples.Num()?TEXT("override"):
            ReplayRunning?TEXT("circuit"):TEXT("static"));
        const FVector Pos=Actor->GetActorLocation();
        const auto Attitude=(Actor->GetActorQuat()*FRotator(0,-180,0).Quaternion()).Rotator();
        WriteTriple(Object,TEXT("enu"),ToENU(Pos)*.01);
        WriteTriple(Object,TEXT("llh"),Geo->TransformUnrealPositionToLongitudeLatitudeHeight(Pos));
        WriteTriple(Object,TEXT("heading_pitch_roll"),FVector(FRotator::ClampAxis(Attitude.Yaw+90),Attitude.Pitch,Attitude.Roll));
        Aircraft->SetObjectField(Pair.Key,Object);
    }
    if(IncludeTruth) Record->SetObjectField(TEXT("aircraft"),Aircraft);
    if(IncludeTruth && ScenicActive) {
        Record->SetBoolField(TEXT("enhanced_scenery"),true);
        Record->SetNumberField(TEXT("parked_count"),ScenicCount);
    }
    Record->SetBoolField(TEXT("layered"),MovingCapture!=nullptr);
    if(ParallaxRequested) Record->SetBoolField(TEXT("fleet_reprojected"),ParallaxActive);
    if(DriftClouds) {
        Record->SetNumberField(TEXT("cloud_shift_east"),CloudShift.X);
        Record->SetNumberField(TEXT("cloud_shift_north"),-CloudShift.Y);
    }
    if(LayoutStamp>=0) Record->SetNumberField(TEXT("layout_stamp"),LayoutStamp);
    auto Cameras=MakeShared<FJsonObject>();
    for(int32 I=0;I<ActiveSensors;++I) {
        if(!Eyes[I].IsValid()) return false;
        auto C=MakeShared<FJsonObject>();
        WriteTriple(C,TEXT("enu"),ToENU(Eyes[I]->GetActorLocation())*.01);
        WriteTriple(C,TEXT("forward"),ToENU(Eyes[I]->GetActorForwardVector()));
        WriteTriple(C,TEXT("right"),ToENU(Eyes[I]->GetActorRightVector()));
        WriteTriple(C,TEXT("up"),ToENU(Eyes[I]->GetActorUpVector()));
        const auto& S=Sensors[I];
        C->SetNumberField(TEXT("ev"),S.EV);
        if(S.LastResponse>=0) {
            C->SetNumberField(TEXT("sigma_center_px"),S.Response.X);
            C->SetNumberField(TEXT("sigma_rim_px"),S.Response.Y);
            C->SetNumberField(TEXT("falloff_ev"),S.Response.Z);
            C->SetNumberField(TEXT("fringe_px"),S.Response.W);
        }
        C->SetBoolField(TEXT("direct"),DirectView(I));
        C->SetNumberField(TEXT("solar_mode"),ShadowModeFor(I));
        C->SetBoolField(TEXT("cached_detail"),DetailSlot(I)!=INDEX_NONE);
        if(FleetScale>1 && DetailSlot(I)!=INDEX_NONE)
            C->SetNumberField(TEXT("moving_samples_across"),CubeSize*FleetScale);
        const auto Noise=NoiseFor(I);
        C->SetNumberField(TEXT("electrons"),Noise.Electrons);
        C->SetNumberField(TEXT("read_e"),Noise.ReadNoise);
        C->SetNumberField(TEXT("noise_key"),Noise.Seed);
        C->SetNumberField(TEXT("fov"),S.Fov);
        if(S.FormatStamp>=0) {
            C->SetNumberField(TEXT("projection"),S.Projection);
            C->SetNumberField(TEXT("fit"),S.Fit);
            C->SetNumberField(TEXT("height"),S.ActiveRows(Edge));
            C->SetNumberField(TEXT("f_px"),S.FocalPixels(Edge));
            C->SetNumberField(TEXT("format_t"),S.FormatStamp);
        }
        C->SetNumberField(TEXT("cx"),S.Cx*Edge-.5);
        C->SetNumberField(TEXT("cy"),S.Cy*Edge-.5);
        C->SetNumberField(TEXT("focal_override_px"),S.RelativeFocal*Edge);
        TArray<TSharedPtr<FJsonValue>> K;
        for(int J=0;J<4;++J) K.Add(MakeShared<FJsonValueNumber>(S.K[J]));
        C->SetArrayField(TEXT("k"),K);
        Cameras->SetObjectField(FString::Printf(TEXT("cam%d"),I),C);
    }
    Record->SetObjectField(TEXT("cameras"),Cameras);
    return FJsonSerializer::Serialize(Record,TJsonWriterFactory<TCHAR,TCondensedJsonPrintPolicy<TCHAR>>::Create(&Text));
}
