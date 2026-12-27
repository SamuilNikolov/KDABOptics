#include "ProjectLens.h"
#include "GlobalShader.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "TextureResource.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, OpticsImaging);

class FProjectLensCS : public FGlobalShader {
    DECLARE_GLOBAL_SHADER(FProjectLensCS);
    SHADER_USE_PARAMETER_STRUCT(FProjectLensCS,FGlobalShader);
    class FAccumulate : SHADER_PERMUTATION_BOOL("OPTICS_ACCUMULATE");
    class FDirect : SHADER_PERMUTATION_BOOL("OPTICS_DIRECT");
    using FPermutationDomain=TShaderPermutationDomain<FAccumulate,FDirect>;
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters,)
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D, PreviousLight)
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D, DirectLight)
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D, DirectMobile)
        SHADER_PARAMETER(float, DirectTan)
        SHADER_PARAMETER(uint32, SampleIndex)
        SHADER_PARAMETER(uint32, SampleCount)
        SHADER_PARAMETER(float, ReadoutFraction)
        SHADER_PARAMETER(float, FalloffEV)
        SHADER_PARAMETER(uint32, DeferResponse)
        SHADER_PARAMETER(FVector4f, SensorGate)
        SHADER_PARAMETER(float, Electrons)
        SHADER_PARAMETER(float, SensorShoulder)
        SHADER_PARAMETER(float, ReadNoise)
        SHADER_PARAMETER(uint32, NoiseKey)
        SHADER_PARAMETER(FVector4f, Precip)
        SHADER_PARAMETER(FVector4f, WeatherEye)
        SHADER_PARAMETER(FVector4f, SunVector)
        SHADER_PARAMETER(float, DiskBoost)
        SHADER_PARAMETER(FVector4f, AirModel)
        SHADER_PARAMETER(FVector4f, CloudOffset)
        SHADER_PARAMETER(uint32, BandCount)
        SHADER_PARAMETER(FVector4f, CloudLight)
        SHADER_PARAMETER_ARRAY(FVector4f, Bands, [3])
        SHADER_PARAMETER_ARRAY(FVector4f, Forms, [3])
        SHADER_PARAMETER(float, ParticleMS)
        SHADER_PARAMETER(float, LampClock)
        SHADER_PARAMETER(float, SupportDiameter)
        SHADER_PARAMETER(float, InsetDetail)
        SHADER_PARAMETER(uint32, SolarMode)
        SHADER_PARAMETER(FVector4f, EyeDeltaCM)
        SHADER_PARAMETER(uint32, CasterCount)
        SHADER_PARAMETER_ARRAY(FVector4f, ShadowOrigin, [5])
        SHADER_PARAMETER_ARRAY(FVector4f, ShadowForward, [5])
        SHADER_PARAMETER_ARRAY(FVector4f, ShadowRight, [5])
        SHADER_PARAMETER(float, ParticleLight)
        SHADER_PARAMETER_RDG_TEXTURE(TextureCube, SceneCube)
        SHADER_PARAMETER_RDG_TEXTURE(TextureCube, MovingCube)
        SHADER_PARAMETER_SAMPLER(SamplerState, NearestSampler)
        SHADER_PARAMETER(uint32, LayerWidth)
        SHADER_PARAMETER(uint32, PlateScale)
        SHADER_PARAMETER_SAMPLER(SamplerState, SceneCubeSampler)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, Result)
        SHADER_PARAMETER(FVector3f, FrontAxis)
        SHADER_PARAMETER(FVector3f, RightAxis)
        SHADER_PARAMETER(FVector3f, UpAxis)
        SHADER_PARAMETER(FVector4f, Radial)
        SHADER_PARAMETER(FVector4f, Lens)
        SHADER_PARAMETER(float, Gain)
        SHADER_PARAMETER(uint32, Edge)
        SHADER_PARAMETER(uint32, Slot)
        SHADER_PARAMETER(uint32, PixelGrid)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Params) {
        return IsFeatureLevelSupported(Params.Platform, ERHIFeatureLevel::SM5);
    }
};
IMPLEMENT_GLOBAL_SHADER(FProjectLensCS,"/Project/Fisheye.usf","ProjectCS",SF_Compute);

class FFocusCS : public FGlobalShader {
    DECLARE_GLOBAL_SHADER(FFocusCS);
    SHADER_USE_PARAMETER_STRUCT(FFocusCS,FGlobalShader);
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters,)
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D, FocusInput)
        SHADER_PARAMETER_SAMPLER(SamplerState, FocusSampler)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, Result)
        SHADER_PARAMETER(FVector4f, Lens)
        SHADER_PARAMETER(FVector4f, Radial)
        SHADER_PARAMETER(FVector4f, Response)
        SHADER_PARAMETER(FVector4f, SensorGate)
        SHADER_PARAMETER(uint32, FocusStage)
        SHADER_PARAMETER(float, VeilFraction)
        SHADER_PARAMETER(uint32, Edge)
        SHADER_PARAMETER(uint32, Slot)
        SHADER_PARAMETER(float, Electrons)
        SHADER_PARAMETER(float, SensorShoulder)
        SHADER_PARAMETER(float, ReadNoise)
        SHADER_PARAMETER(uint32, NoiseKey)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Params) {
        return IsFeatureLevelSupported(Params.Platform, ERHIFeatureLevel::SM5);
    }
};
IMPLEMENT_GLOBAL_SHADER(FFocusCS,"/Project/Fisheye.usf","FocusCS",SF_Compute);

void ProjectLens(FTextureRenderTargetResource* Source,FTextureRenderTargetResource* Target,int32 Edge,TArray<FOpticalView> Views,
        FTextureRenderTargetResource* Moving,int32 CubeWidth,FTextureRenderTargetResource* History,int32 Step,int32 Steps,
        FTextureRenderTargetResource* Detail,float DetailTan,FTextureRenderTargetResource* DetailMoving) {
    ENQUEUE_RENDER_COMMAND(ProjectOpticalViews)(
        [Source,Target,Edge,Views=MoveTemp(Views),Moving,CubeWidth,History,Step,Steps,Detail,DetailTan,DetailMoving](FRHICommandListImmediate& RHICmdList) {
            FRDGBuilder Graph(RHICmdList);
            // The render target itself is one 2D scratch face. TextureRHI holds the resolved cube.
            auto Cube=RegisterExternalTexture(Graph,Source->TextureRHI,TEXT("Optics.Cube"));
            auto Layer=Moving?RegisterExternalTexture(Graph,Moving->TextureRHI,TEXT("Optics.Layer")):Cube;
            auto Atlas=RegisterExternalTexture(Graph,Target->GetRenderTargetTexture(),TEXT("Optics.Atlas"));
            auto Output=Graph.CreateUAV(Atlas);
            auto Previous=History?RegisterExternalTexture(Graph,History->GetRenderTargetTexture(),TEXT("Optics.Previous")):nullptr;
            auto Direct=Detail?RegisterExternalTexture(Graph,Detail->GetRenderTargetTexture(),TEXT("Optics.Direct")):nullptr;
            auto Foreground=DetailMoving?RegisterExternalTexture(Graph,DetailMoving->GetRenderTargetTexture(),TEXT("Optics.DirectMobile")):Direct;
            FProjectLensCS::FPermutationDomain Mode;
            Mode.Set<FProjectLensCS::FAccumulate>(History!=nullptr);
            Mode.Set<FProjectLensCS::FDirect>(Detail!=nullptr);
            TShaderMapRef<FProjectLensCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel),Mode);
            // Reuse two per-eye surfaces across views, allocated only on the last
            // temporal sample and only for a nonzero blur or colour displacement.
            FRDGTextureRef A=nullptr, B=nullptr;
            for(const FOpticalView& V:Views) {
                const bool Blur=V.Response.X!=0 || V.Response.Y!=0 || V.VeilFraction>0;
                const bool Colour=V.Response.W!=0;
                const bool Process=(Step+1==Steps) && (Blur || Colour);
                if(Process && !A) {
                    const auto Desc=FRDGTextureDesc::Create2D(FIntPoint(Edge,Edge),PF_FloatRGBA,
                        FClearValueBinding::None,TexCreate_ShaderResource|TexCreate_UAV);
                    A=Graph.CreateTexture(Desc,TEXT("Optics.EyeA"));
                    B=Graph.CreateTexture(Desc,TEXT("Optics.EyeB"));
                }
                auto* P=Graph.AllocParameters<FProjectLensCS::FParameters>();
                P->SceneCube=Cube;
                P->PreviousLight=Previous;
                P->DirectLight=Direct;
                P->DirectMobile=Foreground;
                P->DirectTan=DetailTan;
                P->SampleIndex=Step; P->SampleCount=Steps;
                P->ReadoutFraction=V.ReadoutFraction;
                P->Electrons=V.Electrons; P->ReadNoise=V.ReadNoise; P->NoiseKey=V.NoiseKey;
                P->Precip=V.Precip; P->WeatherEye=V.WeatherEye; P->ParticleLight=V.ParticleLight;
                P->SunVector=V.SunVector;
                P->DiskBoost=V.DiskBoost;
                P->AirModel=V.AirModel;
                P->CloudOffset=V.CloudOffset;
                P->BandCount=V.BandCount;
                P->CloudLight=V.CloudLight;
                for(int K=0;K<3;++K) {
                    P->Bands[K]=V.Bands[K];
                    P->Forms[K]=V.Forms[K];
                }
                P->ParticleMS=V.ParticleMS;
                P->LampClock=V.LampClock;
                P->SupportDiameter=V.SupportDiameter;
                P->InsetDetail=V.InsetDetail;
                P->SolarMode=V.SolarMode;
                P->EyeDeltaCM=V.EyeDeltaCM;
                P->CasterCount=V.CasterCount;
                for(uint32 I=0;I<V.CasterCount;++I) {
                    P->ShadowOrigin[I]=V.ShadowOrigin[I];
                    P->ShadowForward[I]=V.ShadowForward[I];
                    P->ShadowRight[I]=V.ShadowRight[I];
                }
                P->MovingCube=Layer;
                P->NearestSampler=TStaticSamplerState<SF_Point,AM_Clamp,AM_Clamp,AM_Clamp>::GetRHI();
                P->LayerWidth=(Moving||DetailMoving)?CubeWidth:0;
                P->PlateScale=(DetailMoving && CubeWidth>0 && Direct->Desc.Extent.X==CubeWidth*2)?2u:1u;
                if(Moving && Cube->Desc.Extent.X!=Layer->Desc.Extent.X) P->PlateScale=3u;
                P->SceneCubeSampler=TStaticSamplerState<SF_Bilinear,AM_Clamp,AM_Clamp,AM_Clamp>::GetRHI();
                P->DeferResponse=Process?1u:0u;
                P->SensorGate=V.Gate;
                P->FalloffEV=V.Response.Z;
                P->SensorShoulder=V.SensorShoulder;
                P->Result=Process?Graph.CreateUAV(A):Output;
                P->FrontAxis=V.Forward; P->RightAxis=V.Right; P->UpAxis=V.Up;
                P->Radial=V.Distortion;
                P->Lens=FVector4f(V.CenterX,V.CenterY,V.ThetaMax,V.Focal);
                P->Gain=V.Gain;
                P->Edge=Edge; P->Slot=V.Index;
                P->PixelGrid=V.PixelGrid;
                FComputeShaderUtils::AddPass(Graph,RDG_EVENT_NAME("Optics.Cam%d",V.Index),Shader,P,
                    FIntVector((Edge+7)/8,(Edge+7)/8,1));
                if(!Process) continue;
                TShaderMapRef<FFocusCS> Filter(GetGlobalShaderMap(GMaxRHIFeatureLevel));
                const int32 Last=Colour?2:1;
                for(int32 Pass=Blur?0:2;Pass<=Last;++Pass) {
                    auto* Q=Graph.AllocParameters<FFocusCS::FParameters>();
                    Q->FocusInput=(Pass==1)?B:A;
                    Q->FocusSampler=TStaticSamplerState<SF_Bilinear,AM_Clamp,AM_Clamp,AM_Clamp>::GetRHI();
                    Q->Result=Pass==Last?Output:Graph.CreateUAV(Pass==0?B:A);
                    Q->Lens=FVector4f(V.CenterX,V.CenterY,V.ThetaMax,V.Focal);
                    Q->Radial=V.Distortion;
                    Q->Response=V.Response;
                    Q->SensorShoulder=V.SensorShoulder;
                    Q->VeilFraction=V.VeilFraction;
                    Q->SensorGate=V.Gate;
                    Q->FocusStage=Pass;
                    Q->Edge=Edge; Q->Slot=V.Index;
                    Q->Electrons=V.Electrons; Q->ReadNoise=V.ReadNoise; Q->NoiseKey=V.NoiseKey;
                    FComputeShaderUtils::AddPass(Graph,RDG_EVENT_NAME("Optics.Focus%d.%d",V.Index,Pass),Filter,Q,
                        FIntVector((Edge+7)/8,(Edge+7)/8,1));
                }
            }
            Graph.Execute();
        });
}
