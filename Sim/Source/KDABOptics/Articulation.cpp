#include "OpticsFeed.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"

namespace {
double Ramp(double U) {
    U=FMath::Clamp(U,0.,1.);
    return U*U*(3.-2.*U);
}
// Exact integral of the normalized ramp. Seeking, frame drops and looping
// cannot alter the phase at a given simulation time.
double RampArea(double U) {
    if(U<=0.) return 0.;
    if(U>=1.) return U-.5;
    return U*U*U*(1.-.5*U);
}
}

bool AOpticsFeed::FitSections(AActor* Plane,const FString& Id,FOpticsTrack& T) {
    auto* Root=Plane?Cast<UStaticMeshComponent>(Plane->GetRootComponent()):nullptr;
    if(!Root || Root->Mobility!=EComponentMobility::Movable) return false;
    if(!T.Joints.IsEmpty()) return T.Joints[0].Component.IsValid()&&T.Joints[0].Component->GetOwner()==Plane;
    FString Text;
    TSharedPtr<FJsonObject> Manifest;
    if(!FFileHelper::LoadFileToString(Text,*(FPaths::ProjectDir()/TEXT("../Data/articulation.json"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Manifest) ||
        !Manifest.IsValid() || !Manifest->HasTypedField<EJson::Object>(Id)) return false;
    const auto& Parts=Manifest->GetObjectField(Id)->GetObjectField(TEXT("parts"));
    TMap<FString,UStaticMesh*> Models;
    TMap<FString,FVector> Pivots;
    const TArray<FString> Roles=Id==TEXT("C172P")?
        TArray<FString>{TEXT("Body"),TEXT("RotorC")}:
        TArray<FString>{TEXT("Body"),TEXT("RotorL"),TEXT("RotorR"),TEXT("MainL"),TEXT("MainR"),TEXT("Nose")};
    for(const auto& SectionName:Roles) {
        if(!Parts->HasTypedField<EJson::Object>(SectionName)) return false;
        const auto& Item=Parts->GetObjectField(SectionName);
        const auto& V=Item->GetArrayField(TEXT("pivot"));
        if(V.Num()!=3) return false;
        // The importer reverses OBJ y. The root has a separate 180 degree yaw.
        Pivots.Add(SectionName,FVector(V[0]->AsNumber(),-V[1]->AsNumber(),V[2]->AsNumber()));
        const FString Asset=Id+TEXT("_")+SectionName;
        const FString Path=TEXT("/Game/Moving/")+Asset+TEXT(".")+Asset;
        auto* Mesh=LoadObject<UStaticMesh>(nullptr,*Path);
        if(!Mesh) return false;
        Models.Add(SectionName,Mesh);
    }
    if(Id==TEXT("B739") && (AirlinePaint || FParse::Param(FCommandLine::Get(),TEXT("OpticsAirline")))) {
        if(auto* Variant=LoadObject<UStaticMesh>(nullptr,TEXT("/Game/JetFinish/B739Lab.B739Lab"))) {
            Models[TEXT("Body")]=Variant;
            UE_LOG(LogTemp,Display,TEXT("Optics B739 airline paint active"));
        } else {
            UE_LOG(LogTemp,Warning,TEXT("Optics B739 finish missing, retaining original body"));
        }
    }
    // Every section uses the original ground datum, never recenter on a new bounding box.
    if(!Root->SetStaticMesh(Models[TEXT("Body")])) return false;
    Root->EmptyOverrideMaterials();
    for(const auto& SectionName:Roles) {
        if(SectionName==TEXT("Body")) continue;
        auto* Part=NewObject<UStaticMeshComponent>(Plane,NAME_None,RF_Transient);
        Part->SetMobility(EComponentMobility::Movable);
        Part->SetupAttachment(Root);
        Part->SetStaticMesh(Models[SectionName]);
        if(Id==TEXT("A320neo") && SectionName.StartsWith(TEXT("Rotor")) &&
           FParse::Param(FCommandLine::Get(),TEXT("OpticsFanFinish"))) {
            auto* Surface=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/OpticalFinishes/DA42/Prop.Prop"));
            if(!Surface || Part->GetNumMaterials()!=1) return false;
            Part->SetMaterial(0,Surface);
            if(Part->GetMaterial(0)!=Surface) return false;
            ++DarkFanSections;
        }
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetCanEverAffectNavigation(false);
        Part->RegisterComponent();
        T.Joints.Add(FOpticsJoint{Part,Pivots[SectionName],SectionName});
    }
    UE_LOG(LogTemp,Display,TEXT("Optics %s moving sections %d"),*Id,T.Joints.Num());
    return true;
}

void AOpticsFeed::MoveSections(FOpticsTrack& T) {
    for(auto& J:T.Joints) {
        auto* C=J.Component.Get();
        if(!C) continue;
        const bool Rotor=J.Role.StartsWith(TEXT("Rotor"));
        const bool Visible=Rotor||T.Gear>0.;
        C->SetVisibility(Visible);
        if(!Visible) continue;
        const bool Nose=J.Role==TEXT("Nose");
        const double Degrees=Rotor?T.Shaft:(1.-T.Gear)*(J.Role==TEXT("MainR")?90.:-90.);
        const FQuat Q(Nose?FVector::RightVector:FVector::ForwardVector,FMath::DegreesToRadians(Degrees));
        C->SetRelativeLocationAndRotation(J.Pivot-Q.RotateVector(J.Pivot),Q);
    }
}

bool AOpticsFeed::PoseAirframe(AActor* Plane,const FString& Id,double Gear,double PhaseDegrees) {
    if(GetWorld()->IsGameWorld()||!Plane||!Plane->ActorHasTag(FName(*(TEXT("optics:")+Id)))||
        !(Gear>=0.&&Gear<=1.)||!FMath::IsFinite(PhaseDegrees)) return false;
    auto& T=Tracks.FindOrAdd(Id);
    if(!FitSections(Plane,Id,T)) return false;
    T.Gear=Id==TEXT("C172P")?1.:Gear;
    T.Shaft=PhaseDegrees;
    MoveSections(T);
    return true;
}

void AOpticsFeed::UpdateAirframes(double Now) {
    for(auto& Pair:Tracks) {
        auto& T=Pair.Value;
        if(T.Joints.IsEmpty()) continue;
        if(T.ManualMotion || !ReplayRunning || !T.Samples.IsEmpty()) {
            if(!T.ManualMotion) T.Rpm=0.;
            if(T.LastMotion>=0.) T.Shaft=FMath::Fmod(T.Shaft+6.*T.Rpm*(Now-T.LastMotion),360.);
        } else if(T.Period>0.) {
            const double S=FMath::Fmod(Playhead+T.Offset,T.Period);
            const bool Jet=Pair.Key==TEXT("A320neo")||Pair.Key==TEXT("B739");
            const bool Fixed=Pair.Key==TEXT("C172P");
            const double Duration=Jet?8.:5.;
            T.Gear=Fixed?1.:1.-Ramp((S-T.Lift-2.)/Duration)+Ramp((S-T.Final+Duration)/Duration);
            const double Rise=T.Lift*.5, Fall=T.Touch+8.-T.Final;
            const double Idle=Jet?917.:813., Delta=(Jet?4387.:Fixed?2527.:2237.)-Idle;
            const double Turns=(T.Period*Idle+Delta*(T.Final+(Fall-Rise)*.5))/60.;
            const double Trim=60.*(FMath::RoundToDouble(Turns)-Turns)/T.Period;
            T.Rpm=Idle+Trim+Delta*(Ramp(S/Rise)-Ramp((S-T.Final)/Fall));
            T.Shaft=FMath::Fmod(6.*((Idle+Trim)*S+Delta*(Rise*RampArea(S/Rise)-Fall*RampArea((S-T.Final)/Fall))),360.);
        }
        T.LastMotion=Now;
        MoveSections(T);
    }
}
