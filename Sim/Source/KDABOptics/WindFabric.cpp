#include "OpticsFeed.h"
#include "ProceduralMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Components/SceneCaptureComponent.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"

namespace {
constexpr int32 Around=16;
struct FWindStrip {
    TArray<FVector> Positions,Normals;
    TArray<int32> Indices;
    void Append(FVector Center,FVector Along,FVector Side,double Radius,double Fold,bool Join,bool Create) {
        const FVector Up=FVector::CrossProduct(Along,Side).GetSafeNormal();
        const int32 Base=Positions.Num();
        for(int32 J=0;J<Around;++J) {
            const double A=2.*PI*J/Around;
            const FVector N=Side*FMath::Cos(A)+Up*FMath::Sin(A);
            const double Wrinkle=1.+.042*FMath::Sin(5.*A+Fold)+.028*FMath::Cos(3.*A-1.3*Fold);
            const FVector Point=100.*(Center+Radius*Wrinkle*N);
            Positions.Add(Point);Positions.Add(Point);
            Normals.Add(N);Normals.Add(-N);
        }
        if(Create && Join) for(int32 J=0;J<Around;++J) {
            const int32 A=Base+2*J,B=Base+2*((J+1)%Around),C=A-2*Around,D=B-2*Around;
            // UE uses clockwise triangles. Back faces have separate inward normals.
            Indices.Append({C,A,B,C,B,D,C+1,B+1,A+1,C+1,D+1,B+1});
        }
    }
};
}

bool AOpticsFeed::MakeWindFabric(const FString& Folder) {
    FString Text;
    TSharedPtr<FJsonObject> Config;
    if(!FFileHelper::LoadFileToString(Text,*(Folder/TEXT("ConeLab/bases.json"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Config) || !Config.IsValid()) return false;
    const TArray<TSharedPtr<FJsonValue>>* Bases=nullptr;
    if(!Config->TryGetArrayField(TEXT("positions"),Bases) || Bases->Num()!=4) return false;
    UMaterialInterface* Parent=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    if(!Parent) return false;
    const FName Tint(TEXT("Color"));
    FLinearColor BaseColor;
    if(!Parent->GetVectorParameterValue(FMaterialParameterInfo(Tint),BaseColor)) return false;
    TArray<UMaterialInstanceDynamic*> Cloth;
    for(const FColor Color : {FColor(229,73,25),FColor(218,219,208),FColor(124,131,134)}) {
        auto* M=UMaterialInstanceDynamic::Create(Parent,this);
        if(!M) return false;
        M->SetVectorParameterValue(Tint,FLinearColor::FromSRGBColor(Color));
        Cloth.Add(M);
    }
    for(const auto& Value:*Bases) {
        const auto& P=Value->AsArray();
        if(P.Num()!=3) return false;
        auto* Mesh=NewObject<UProceduralMeshComponent>(this);
        Mesh->SetMobility(EComponentMobility::Movable);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Mesh->SetCanEverAffectNavigation(false);
        Mesh->SetCastShadow(false);
        Mesh->SetWorldLocation(100.*FVector(P[0]->AsNumber(),-P[1]->AsNumber(),P[2]->AsNumber()+5.7));
        Mesh->RegisterComponent();
        for(int32 S=0;S<3;S++) Mesh->SetMaterial(S,Cloth[S]);
        WindFabric.Add(Mesh);
    }
    AdvanceWindFabric(0.,true);
    return true;
}

void AOpticsFeed::RouteWindFabric(USceneCaptureComponent* Scene,bool Moving) {
    for(const auto& Mesh:WindFabric) {
        if(Moving) Scene->ShowOnlyComponent(Mesh);
        else Scene->HideComponent(Mesh);
    }
}

void AOpticsFeed::AdvanceWindFabric(double T,bool Create) {
    // Synthetic display model. Integrate unit tangents to hold fabric length
    // constant as speed changes. The incoming speed is in m/s east and south.
    const double Speed=FMath::Sqrt(double(Precip.Z)*Precip.Z+double(Precip.W)*Precip.W);
    if(Speed>.05) WindYaw=FMath::Atan2(double(Precip.W),double(Precip.Z));
    const double Extension=FMath::Clamp(Speed/7.7,0.,1.);
    const double Flutter=FMath::Min(1.,Speed/3.);
    for(int32 K=0;K<WindFabric.Num();++K) {
        auto* Mesh=WindFabric[K].Get();
        const double Phase=1.9*K+T*(3.4+.14*FMath::Min(Speed,15.));
        const double Heading=WindYaw+.042*Flutter*FMath::Sin(.7*Phase);
        const FVector Axis(FMath::Cos(Heading),FMath::Sin(Heading),0.);
        const FVector Side(-Axis.Y,Axis.X,0.);
        FWindStrip Section[3];
        FVector Center=.59*Axis;
        Section[2].Append(FVector::ZeroVector,Axis,Side,.039,0.,false,Create);
        Section[2].Append(Center,Axis,Side,.039,0.,true,Create);
        FVector Prev=Axis;
        for(int32 I=0;I<=20;I++) {
            const double F=I/20.;
            const double Sag=(1.-Extension)*(.21+1.27*(1.-FMath::Exp(-5.*F)))+.04*F;
            const double Wave=Flutter*F;
            const double Bend=FMath::Min(1.525,Sag+Wave*.085*FMath::Sin(Phase*1.6-9.*F));
            const double Deflect=Wave*(.14*FMath::Sin(Phase-8.*F)+.05*FMath::Cos(2.4*Phase-11.*F));
            const FVector Along=(Axis*FMath::Cos(Bend)-FVector::UpVector*FMath::Sin(Bend)+Side*Deflect).GetSafeNormal();
            if(I>0) Center+=(3.59/20.)*(Along+Prev).GetSafeNormal();
            const FVector Cross=(Side-Along*FVector::DotProduct(Side,Along)).GetSafeNormal();
            const double Radius=(.49-.312*F)*(1.-.21*F*(1.-Extension));
            const double Fold=5.*F+Phase*Wave;
            if(I>0) Section[((I-1)/4)%2].Append(Center,Along,Cross,Radius,Fold,true,Create);
            if(I%4==0 && I<20) Section[(I/4)%2].Append(Center,Along,Cross,Radius,Fold,false,Create);
            Prev=Along;
        }
        for(int32 S=0;S<3;S++) {
            auto& Data=Section[S];
            if(Create) Mesh->CreateMeshSection(S,Data.Positions,Data.Indices,Data.Normals,{},{},{},false);
            else Mesh->UpdateMeshSection(S,Data.Positions,Data.Normals,{},{},{});
        }
    }
}
