#include "OpticsFeed.h"
#include "Cesium3DTileset.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMeshActor.h"
#include "Materials/MaterialInterface.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"

namespace {
// Build a local file URI from the actual project path. Percent-encode UTF-8
// byte by byte so that spaces and non-ASCII Windows account paths survive.
FString TileUri(FString Local) {
    FPaths::NormalizeFilename(Local);
    const FTCHARToUTF8 Bytes(*Local);
    FString Result=Local.StartsWith(TEXT("/"))?TEXT("file://"):TEXT("file:///");
    for(int32 I=0;I<Bytes.Length();++I) {
        const uint8 B=static_cast<uint8>(Bytes.Get()[I]);
        if((B>='a' && B<='z') || (B>='A' && B<='Z') || (B>='0' && B<='9') ||
           B=='_' || B=='.' || B=='-' || B=='~' || B=='/' || B==':') Result.AppendChar(TCHAR(B));
        else Result+=FString::Printf(TEXT("%%%02X"),uint32(B));
    }
    return Result;
}

struct FStandingPlane {
    FString Name, Model;
    FVector Enu, Angles;
    double Phase=0;
};

bool Triple(const FJsonObject& J,const TCHAR* Key,FVector& V,double Limit) {
    const TArray<TSharedPtr<FJsonValue>>* Items=nullptr;
    if(!J.TryGetArrayField(Key,Items) || Items->Num()!=3) return false;
    for(int32 I=0;I<3;++I) {
        const auto& Item=(*Items)[I];
        if(!Item.IsValid() || Item->Type!=EJson::Number || !Item->TryGetNumber(V[I]) ||
           !FMath::IsFinite(V[I]) || FMath::Abs(V[I])>Limit) return false;
    }
    return true;
}

bool ReadParking(const FString& Path,TArray<FStandingPlane>& Layout) {
    FString Json;
    TSharedPtr<FJsonObject> Manifest;
    const TArray<TSharedPtr<FJsonValue>>* Rows=nullptr;
    if(!FFileHelper::LoadFileToString(Json,*Path) ||
       !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json),Manifest) || !Manifest.IsValid() ||
       !Manifest->TryGetArrayField(TEXT("aircraft"),Rows) || Rows->Num()<1 || Rows->Num()>64) return false;
    TSet<FString> Names;
    for(const auto& Item:*Rows) {
        if(!Item.IsValid() || Item->Type!=EJson::Object) return false;
        const auto& J=Item->AsObject();
        FStandingPlane P;
        if(!J.IsValid() || !J->TryGetStringField(TEXT("id"),P.Name) || Names.Contains(P.Name) ||
           P.Name.IsEmpty() || P.Name.Len()>10 || !J->TryGetStringField(TEXT("model"),P.Model) ||
           !Triple(*J,TEXT("enu"),P.Enu,3000) || !Triple(*J,TEXT("attitude"),P.Angles,360) ||
           !J->TryGetNumberField(TEXT("shaft"),P.Phase) || !FMath::IsFinite(P.Phase) ||
           P.Phase<0 || P.Phase>=360) return false;
        if(P.Model!=TEXT("C172P") && P.Model!=TEXT("DA42") && P.Model!=TEXT("DA62") &&
           P.Model!=TEXT("B739") && P.Model!=TEXT("A320neo")) return false;
        Names.Add(P.Name);
        Layout.Add(P);
    }
    return true;
}
}

bool AOpticsFeed::PrepareScenicSite(ACesium3DTileset* Site,bool WithParking) {
    if(!Site || !GetWorld()) return false;
    if(ScenicActive) return WithParking==(ScenicCount>0);
    const FString Folder=FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir()/TEXT("KDABTiles"));
    const bool StreamCity=FParse::Param(FCommandLine::Get(),TEXT("OpticsHybrid"));
    const bool Finish=FParse::Param(FCommandLine::Get(),TEXT("OpticsFinish"));
    const bool Grove=StreamCity && FParse::Param(FCommandLine::Get(),TEXT("OpticsCrown"));
    const bool Copse=Grove && FParse::Param(FCommandLine::Get(),TEXT("OpticsCopse"));
    const bool Meadow=Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsMeadow"));
    const bool Roof=Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsRoof"));
    const TCHAR* Manifest=StreamCity?TEXT("Hybrid.json"):TEXT("Scenic.json");
    if(Finish) Manifest=TEXT("RunwayLab.json");
    if(Grove) Manifest=TEXT("CrownLab.json");
    if(Copse) Manifest=TEXT("CopseLab.json");
    if(Meadow) Manifest=TEXT("MeadowLab.json");
    if(Roof) Manifest=Meadow?TEXT("RoofMeadowLab.json"):TEXT("RoofLab.json");
    // The static tiles are selected before StartImaging. Choose both sides
    // of the cable substitution here so the original never renders twice.
    int32 LayerEdge=CubeSize;
    FParse::Value(FCommandLine::Get(),TEXT("OpticsCube="),LayerEdge);
    ResolveCables=Copse && LayerEdge<=1536 && FParse::Param(FCommandLine::Get(),TEXT("OpticsCables"))
        && FParse::Param(FCommandLine::Get(),TEXT("OpticsLayered")) && !FParse::Param(FCommandLine::Get(),TEXT("OpticsSequence"));
    FString Filename=ResolveCables ? FString(TEXT("Cable"))+Manifest : FString(Manifest);
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsSheds")))
        Filename=FString(TEXT("Shed"))+Filename;
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsBoughs")))
        Filename=FString(TEXT("Bough"))+Filename;
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsWoodline")))
        Filename=FString(TEXT("Woodline"))+Filename;
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsMown")))
        Filename=FString(TEXT("Mown"))+Filename;
    const bool LiveFabric=Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsFabric"));
    if(LiveFabric) Filename=FString(TEXT("Cone"))+Filename;
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsSheds")) &&
       FParse::Param(FCommandLine::Get(),TEXT("OpticsPark")))
        Filename=FString(TEXT("Park"))+Filename;
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsLot")))
        Filename=FString(TEXT("Lot"))+Filename;
    if(Copse && FParse::Param(FCommandLine::Get(),TEXT("OpticsTerminal")))
        Filename=FString(TEXT("Terminal"))+Filename;
    int32 Aisle=0;
    FParse::Value(FCommandLine::Get(),TEXT("OpticsAisle="),Aisle);
    if(Aisle==1 || Aisle==2) Filename=FString::Printf(TEXT("Aisle%d"),Aisle)+Filename;
    if(FParse::Param(FCommandLine::Get(),TEXT("OpticsPatina")))
        Filename=FString(TEXT("Patina"))+Filename;
    const FString Path=Folder/Filename;
    TArray<FStandingPlane> Layout;
    if(!FPaths::FileExists(Path) || (WithParking && !ReadParking(Folder/TEXT("Scenic/parking.json"),Layout))) return false;
    TArray<AStaticMeshActor*> Created;
    FActorSpawnParameters Params;
    Params.ObjectFlags|=RF_Transient;
    Params.Owner=this;
    Params.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
    // Static clutter uses separate actors. It belongs in the cached background
    // and is never registered as image evidence, live truth, or a control target.
    for(const auto& P:Layout) {
        const FVector At=FVector(P.Enu.X,-P.Enu.Y,P.Enu.Z)*100.;
        const FQuat Aim=FRotator(P.Angles.Y,P.Angles.X-90.,P.Angles.Z).Quaternion()*FRotator(0,180,0).Quaternion();
        auto* Plane=GetWorld()->SpawnActor<AStaticMeshActor>(AStaticMeshActor::StaticClass(),FTransform(Aim,At),Params);
        if(!Plane) break;
        Created.Add(Plane);
        auto* Body=Plane->GetStaticMeshComponent();
        Body->SetMobility(EComponentMobility::Movable);
        Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Body->SetCanEverAffectNavigation(false);
        Plane->Tags.Add(FName(*(TEXT("stand:")+P.Name)));
#if WITH_EDITOR
        Plane->SetActorLabel(TEXT("Parked_")+P.Name+TEXT("_")+P.Model,false);
#endif
        FOpticsTrack Stationary;
        if(!FitSections(Plane,P.Model,Stationary)) break;
        Stationary.Gear=1.;
        Stationary.Shaft=P.Phase;
        MoveSections(Stationary);
        if(!Plane->GetActorLocation().Equals(At,.015) || !Plane->GetActorQuat().Equals(Aim,1.e-5)) break;
        ++ScenicCount;
    }
    if(ScenicCount!=Layout.Num()) {
        for(auto* Plane:Created) Plane->Destroy();
        ScenicCount=0;
        return false;
    }
    int32 Leaf=0;
    if(Grove && FParse::Value(FCommandLine::Get(),TEXT("OpticsLeaf="),Leaf) && Leaf>0 && Leaf<=3) {
        const TCHAR* Choices[]={TEXT("/Game/CrownLab/M_LeafScatter.M_LeafScatter"),
            TEXT("/Game/CrownLab/M_LeafCluster.M_LeafCluster"),TEXT("/Game/CrownLab/M_LeafSoft.M_LeafSoft")};
        auto* CanopyMaterial=LoadObject<UMaterialInterface>(nullptr,Choices[Leaf-1]);
        if(!CanopyMaterial) return false;
        Site->SetTranslucentMaterial(CanopyMaterial);
        UE_LOG(LogTemp,Display,TEXT("Optics leaf model %d active"),Leaf);
    }
    if(LiveFabric && !MakeWindFabric(Folder)) {
        UE_LOG(LogTemp,Error,TEXT("Optics wind fixture setup failed"));
        return false;
    }
    Site->SetUrl(TileUri(Path));
    ScenicActive=true;
    UE_LOG(LogTemp,Display,TEXT("Optics enhanced scenery parked=%d"),ScenicCount);
    return true;
}
