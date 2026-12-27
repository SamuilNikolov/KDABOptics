#include "OpticsFeed.h"
#include "Components/VolumetricCloudComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

bool AOpticsFeed::ApplyDecks(const TSharedPtr<FJsonObject>& Inputs,double Stamp) {
    const TArray<TSharedPtr<FJsonValue>>* DeckRows=nullptr;
    if(!Inputs->TryGetArrayField(TEXT("layers"),DeckRows) || DeckRows->Num()<1 || DeckRows->Num()>3) return false;
    const TCHAR* Keys[]={TEXT("base_m"),TEXT("thickness_m"),TEXT("coverage"),TEXT("density"),TEXT("scale_m"),TEXT("billow")};
    const double Min[]={150.,100.,0.,.01,200.,0.};
    const double Max[]={10000.,7500.,1.,3.,16000.,1.};
    double Values[3][8]={};
    double Base=18000.,Top=0.,Previous=0.,Clear=1.,Peak=0.;
    for(int32 I=0;I<DeckRows->Num();++I) {
        const auto& Item=(*DeckRows)[I];
        if(!Item.IsValid() || Item->Type!=EJson::Object) return false;
        const auto Layer=Item->AsObject();
        if(!Layer.IsValid() || (Layer->Values.Num()!=6 && Layer->Values.Num()!=8)) return false;
        // Missing layer wind inherits the live surface wind at render time.
        Values[I][6]=1000.;
        if(Layer->Values.Num()==8) {
            for(int32 J=6;J<8;++J) {
                const TCHAR* Key=J==6?TEXT("wind_east_mps"):TEXT("wind_north_mps");
                double& V=Values[I][J];
                if(!Layer->HasTypedField<EJson::Number>(Key) || !Layer->TryGetNumberField(Key,V) ||
                    !FMath::IsFinite(V) || FMath::Abs(V)>60.) return false;
            }
        }
        for(int32 J=0;J<6;++J) {
            auto& V=Values[I][J];
            if(!Layer->HasTypedField<EJson::Number>(Keys[J]) || !Layer->TryGetNumberField(Keys[J],V)
               || !FMath::IsFinite(V) || V<Min[J] || V>Max[J]) return false;
        }
        const auto& Row=Values[I];
        if(Row[0]<Previous) return false;
        Previous=Row[0]+Row[1];
        if(Row[2]>0.) {
            Base=FMath::Min(Base,Row[0]);
            Top=Previous;
            Clear*=1.-Row[2];
            Peak=FMath::Max(Peak,Row[3]);
        }
    }
    // The sensor integrates the decks along each calibrated ray. Do not
    // bake an additional stock layer into the cached scene underneath.
    if(Clouds) Clouds->SetVisibility(false);
    for(int32 I=0;I<3;++I) {
        const auto& V=Values[I];
        CloudBands[I]=FVector4f(V[0],V[1],V[2],V[3]);
        CloudForms[I]=FVector4f(V[4],V[5],V[6],-V[7]);
    }
    if(Top<=0.) {
        Base=Values[0][0];
        Top=Base+Values[0][1];
    }
    ActiveDecks=*DeckRows;
    CloudStamp=Stamp; CloudCover=1.-Clear; CloudDensity=Peak; CloudBaseM=Base; CloudDepthM=Top-Base;
    UpdateCloudLight();
    HaveBackground=false; LoadedFrames=0; WeatherFrames=36;
    return true;
}

bool AOpticsFeed::ApplyClouds(const TSharedPtr<FJsonObject>& Inputs) {
    if(!Inputs.IsValid()) return false;
    auto Read=[&](const TCHAR* Key,double& V,double Low,double High) {
        return Inputs->HasTypedField<EJson::Number>(Key) && Inputs->TryGetNumberField(Key,V)
            && FMath::IsFinite(V) && V>=Low && V<=High;
    };
    double Stamp,Cover,Density,Base,Depth;
    if(!Read(TEXT("t"),Stamp,0,1.e11)||Stamp<=CloudStamp) return false;
    if(Inputs->HasField(TEXT("layers"))) return ApplyDecks(Inputs,Stamp);
    if(!Read(TEXT("coverage"),Cover,0,1)||!Read(TEXT("density"),Density,.01,3)||
       !Read(TEXT("base_m"),Base,150,10000)||!Read(TEXT("thickness_m"),Depth,100,7500)) return false;

    const FName CoverName(TEXT("Cloud_GlobalCoverage"));
    const FName DensityName(TEXT("Cloud_GlobalDensity"));
    if(Cover>0 && !CloudMaterial) {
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
        if(!Clouds) {
            Clouds=NewObject<UVolumetricCloudComponent>(this);
            Clouds->SetMobility(EComponentMobility::Movable);
        }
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
        if(!Clouds->IsRegistered()) Clouds->RegisterComponent();
    }
    if(Clouds && !ActiveDecks.IsEmpty() && CloudMaterial) {
        Clouds->SetMaterial(CloudMaterial);
        Clouds->SetTracingMaxDistance(48.f);
        Clouds->SetViewSampleCountScale(CloudStudy>0?1.5f:.65f);
        Clouds->SetShadowViewSampleCountScale(CloudStudy>0?1.f:.4f);
    }
    ActiveDecks.Reset();
    if(Clouds && Cover<=0.) Clouds->SetVisibility(false);
    if(Clouds && CloudMaterial) {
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
