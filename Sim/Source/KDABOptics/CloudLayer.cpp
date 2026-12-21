#include "OpticsFeed.h"
#include "Components/VolumetricCloudComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Dom/JsonObject.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

bool AOpticsFeed::ApplyClouds(const TSharedPtr<FJsonObject>& Inputs) {
    if(!Inputs.IsValid()) return false;
    auto Read=[&](const TCHAR* Key,double& V,double Low,double High) {
        return Inputs->HasTypedField<EJson::Number>(Key) && Inputs->TryGetNumberField(Key,V)
            && FMath::IsFinite(V) && V>=Low && V<=High;
    };
    double Stamp,Cover,Density,Base,Depth;
    if(!Read(TEXT("t"),Stamp,0,1.e11)||Stamp<=CloudStamp||
       !Read(TEXT("coverage"),Cover,0,1)||!Read(TEXT("density"),Density,.01,3)||
       !Read(TEXT("base_m"),Base,150,10000)||!Read(TEXT("thickness_m"),Depth,100,7500)) return false;

    const FName CoverName(TEXT("Cloud_GlobalCoverage"));
    const FName DensityName(TEXT("Cloud_GlobalDensity"));
    if(Cover>0 && !Clouds) {
        auto* Parent=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst.m_SimpleVolumetricCloud_Inst"));
        if(!Parent) return false;
        float C=0,D=0;
        if(!Parent->GetScalarParameterValue(FMaterialParameterInfo(CoverName),C) ||
           !Parent->GetScalarParameterValue(FMaterialParameterInfo(DensityName),D)) {
            UE_LOG(LogTemp,Error,TEXT("Optics cloud controls unavailable"));
            return false;
        }
        UE_LOG(LogTemp,Display,TEXT("Optics default cloud coverage %.4f density %.4f"),C,D);
        CloudMaterial=UMaterialInstanceDynamic::Create(Parent,this);
        if(!CloudMaterial) return false;
        Clouds=NewObject<UVolumetricCloudComponent>(this);
        Clouds->SetMobility(EComponentMobility::Movable);
        Clouds->SetMaterial(CloudMaterial);
        Clouds->SetTracingMaxDistance(48.f);
        Clouds->SetViewSampleCountScale(.65f);
        Clouds->SetShadowViewSampleCountScale(.4f);
        // Vary the stock volume material only on this component. The camera
        // caches a single sky per pose, so extra ray samples affect setup.
        FParse::Value(FCommandLine::Get(),TEXT("OpticsCloudStudy="),CloudStudy);
        if(CloudStudy>0 && CloudStudy<=7) {
            Clouds->SetViewSampleCountScale(1.5f);
            Clouds->SetShadowViewSampleCountScale(1.f);
            auto Adjust=[&](FName Parameter,float Factor) -> float {
                const FMaterialParameterInfo Info(Parameter);
                float Value=0.f;
                FLinearColor Channels;
                if(Parent->GetScalarParameterValue(Info,Value)) {
                    if(Value==0.f) return 1.f;
                    CloudMaterial->SetScalarParameterValue(Parameter,Value*Factor);
                } else if(Parent->GetVectorParameterValue(Info,Channels)) {
                    if(Channels==FLinearColor::Transparent) return 1.f;
                    CloudMaterial->SetVectorParameterValue(Parameter,Channels*Factor);
                } else return 1.f;
                return Factor;
            };
            if(CloudStudy==2 || CloudStudy>=5)
                NoiseFactor=Adjust(FName(TEXT("Noise_Strength")),CloudStudy==7 ? 1.26f : 1.45f);
            if(CloudStudy>=3)
                LayoutFactor=Adjust(FName(TEXT("Layout_CloudGlobalScale")),(CloudStudy==3 || CloudStudy==6) ? .64f : (CloudStudy==7 ? .82f : 1.65f));
        } else CloudStudy=0;
        Clouds->SetVisibility(false);
        Clouds->RegisterComponent();
    }
    if(Clouds) {
        // The stock material takes a signed bias and a small extinction
        // coefficient. At 0.5 / 1 use its original -0.2 / 0.008 parameters.
        CloudMaterial->SetScalarParameterValue(CoverName,float(Cover-.7));
        CloudMaterial->SetScalarParameterValue(DensityName,float(Density*.008));
        Clouds->SetLayerBottomAltitude(float(Base/1000.));
        Clouds->SetLayerHeight(float(Depth/1000.));
        Clouds->SetVisibility(Cover>0);
    }
    CloudStamp=Stamp;CloudCover=Cover;CloudDensity=Density;CloudBaseM=Base;CloudDepthM=Depth;
    UpdateCloudLight();
    HaveBackground=false;LoadedFrames=0;WeatherFrames=24;
    UE_LOG(LogTemp,Display,TEXT("Optics cloud coverage=%.3f density=%.3f base=%.1fm depth=%.1fm"),Cover,Density,Base,Depth);
    return true;
}
