#pragma once
#include "CoreMinimal.h"
struct FOpticalView {
    FVector3f Forward, Right, Up;
    FVector4f Distortion;
    float CenterX, CenterY, ThetaMax, Focal, Gain;
    int32 Index, PixelGrid;
    float Electrons=0, ReadNoise=0;
    uint32 NoiseKey=0;
    FVector4f Response=FVector4f(0,0,0,0);
    FVector4f Precip=FVector4f(0,0,0,0);
    FVector4f WeatherEye=FVector4f(0,0,0,0);
    float ParticleLight=0;
    FVector4f Gate=FVector4f(0,0,0,1);
    FVector4f SunVector=FVector4f(0,0,0,0);
    FVector4f AirModel=FVector4f(0,0,0,0);
    FVector4f CloudOffset=FVector4f(0,0,0,0);
    uint32 BandCount=0;
    FVector4f CloudLight=FVector4f(0,0,0,0);
    FVector4f Bands[3]={FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0)};
    FVector4f Forms[3]={FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0)};
    float ParticleMS=0.f;
    float LampClock=-1.f;
    float SupportDiameter=0.f;
    float InsetDetail=0.f;
    uint32 SolarMode=0;
    float ReadoutFraction=0.f;
    float SensorShoulder=0.f;
    float VeilFraction=0.f;
    float DiskBoost=0.f;
    FVector4f EyeDeltaCM=FVector4f(0,0,0,0);
    uint32 CasterCount=0;
    FVector4f ShadowOrigin[5]={FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0)};
    FVector4f ShadowForward[5]={FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0)};
    FVector4f ShadowRight[5]={FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0),FVector4f(0,0,0,0)};
};
OPTICSIMAGING_API void ProjectLens(class FTextureRenderTargetResource* Source, class FTextureRenderTargetResource* Target,
    int32 Edge, TArray<FOpticalView> Views,FTextureRenderTargetResource* Moving=nullptr,int32 CubeWidth=0,
    FTextureRenderTargetResource* History=nullptr,int32 Step=0,int32 Steps=1,
    FTextureRenderTargetResource* Detail=nullptr,float DetailTan=0,
    FTextureRenderTargetResource* DetailMoving=nullptr);
