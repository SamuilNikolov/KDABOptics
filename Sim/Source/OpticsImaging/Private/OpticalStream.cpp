#include "OpticalStream.h"
#include "GlobalShader.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "RHIGPUReadback.h"
#include "Misc/CommandLine.h"
#include "TextureResource.h"
#include "ProfilingDebugging/CpuProfilerTrace.h"
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
#endif

class FPackOpticalAtlasCS : public FGlobalShader {
    DECLARE_GLOBAL_SHADER(FPackOpticalAtlasCS);
    SHADER_USE_PARAMETER_STRUCT(FPackOpticalAtlasCS,FGlobalShader);
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters,)
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D,LinearAtlas)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<uint>,Packed)
        SHADER_PARAMETER(uint32,Width)
        SHADER_PARAMETER(uint32,Height)
        SHADER_PARAMETER(uint32,FirstRow)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Params) {
        return IsFeatureLevelSupported(Params.Platform,ERHIFeatureLevel::SM5);
    }
};
IMPLEMENT_GLOBAL_SHADER(FPackOpticalAtlasCS,"/Project/PackAtlas.usf","PackCS",SF_Compute);

// Only the render thread touches pending buffers or updates the map after startup.
// Sequence numbers use aligned 64-bit stores. A slow reader can never stall Unreal.
class FOpticalStream {
    static constexpr uint32 Header=128, Offset=16384, Depth=3;
    struct FRead {
        TUniquePtr<FRHIGPUBufferReadback> Gpu;
        int32 Frame=0;
        double Time=0.;
        FString Meta;
    };
    FRead Pending[Depth];
    uint32 Head=0,Count=0,Width=0,Height=0,Bytes=0,Stride=0;
    uint32 CopyWidth=0,CopyHeight=0,CopyBytes=0,FirstRow=0;
    uint8* Base=nullptr;
    uint64 Serial=0,Skipped=0,Requested=0;
#if PLATFORM_WINDOWS
    HANDLE Mapping=nullptr;
#endif
    template<typename T> static void Put(uint8* Where,T Value) {
        FMemory::Memcpy(Where,&Value,sizeof(T));
    }
    static void Publish(uint8* Where,int64 Value) {
        FPlatformAtomics::InterlockedExchange(reinterpret_cast<volatile int64*>(Where),Value);
    }
    void Drop() { Publish(Base+40,++Skipped); }
    void Release(FRead& Read) {
        TRACE_CPUPROFILER_EVENT_SCOPE(Optics_ReadbackPublish);
        FTCHARToUTF8 Text(*Read.Meta);
        if(Text.Length()<=0 || Text.Length()>int32(Offset-64)) { Drop(); return; }
        const uint64 Next=Serial+1;
        uint8* Slot=Base+Header+(Next%2)*Stride;
        const void* Src=Read.Gpu->Lock(CopyBytes);
        if(!Src) { Drop(); return; }
        Publish(Slot,2*Next-1);
        Put(Slot+8,uint32(Text.Length())); Put(Slot+12,Read.Frame);
        Put(Slot+16,Read.Time);
        FMemory::Memcpy(Slot+64,Text.Get(),Text.Length());
        // Preserve the public 3x2 stride, including the inactive black cells.
        if(CopyWidth==Width) FMemory::Memcpy(Slot+Offset,Src,CopyBytes);
        else for(uint32 Y=0;Y<CopyHeight;++Y)
            FMemory::Memcpy(Slot+Offset+4*Width*Y,static_cast<const uint8*>(Src)+4*CopyWidth*Y,4*CopyWidth);
        Read.Gpu->Unlock();
        Put(Slot+24,double(FPlatformTime::Cycles64())*FPlatformTime::GetSecondsPerCycle());
        Publish(Slot,2*Next);
        Publish(Base+32,Next);
        Serial=Next;
    }
public:
    bool Open(int32 Edge) {
#if PLATFORM_WINDOWS
        int32 Active=6;
        const TCHAR* Args=FCommandLine::Get();
        const bool SingleUHD=FParse::Param(Args,TEXT("OpticsSingleUHD"));
        const bool WindowUHD=FParse::Param(Args,TEXT("OpticsWindowUHD"));
        if(WindowUHD && !SingleUHD) return false;
        if(SingleUHD ? Edge!=3840 : (Edge<256 || (Edge>1536 && Edge!=1920))) return false;
        if(FParse::Param(Args,TEXT("OpticsCropTransfer")) && FParse::Param(Args,TEXT("RenderOffscreen")))
            FParse::Value(Args,TEXT("OpticsActive="),Active);
        if(SingleUHD && Active!=1) return false;
        Active=FMath::Clamp(Active,1,6);
        // V3 stores only the centered 16:9 sensor rows from the V2 square.
        // The atlas, lens model and all shader sampling coordinates stay native.
        if(Edge>1536 && Active!=1) return false;
        Width=SingleUHD?Edge:3*Edge;
        Height=WindowUHD?2160:(SingleUHD?Edge:2*Edge);
        FirstRow=WindowUHD?840:0;
        Bytes=Width*Height*4;
        CopyWidth=Edge*FMath::Min(3,Active);
        CopyHeight=Active<=3?FMath::Min(uint32(Edge),Height):Height;
        CopyBytes=4*CopyWidth*CopyHeight;
        Stride=Align(Offset+Bytes,64u);
        const uint32 Total=Header+2*Stride;
        const uint32 Pid=FPlatformProcess::GetCurrentProcessId();
        const FString Name=FString::Printf(TEXT("Local\\KDABOpticsV1_%u"),Pid);
        Mapping=::CreateFileMappingW(INVALID_HANDLE_VALUE,nullptr,PAGE_READWRITE,0,Total,*Name);
        if(!Mapping || ::GetLastError()==ERROR_ALREADY_EXISTS) return false;
        Base=static_cast<uint8*>(::MapViewOfFile(Mapping,FILE_MAP_WRITE,0,0,Total));
        if(!Base) return false;
        FMemory::Memzero(Base,Total);
        if(CopyBytes<Bytes) {
            for(uint32 Sl=0;Sl<2;++Sl) {
                auto* Black=reinterpret_cast<uint32*>(Base+Header+Sl*Stride+Offset);
                for(uint32 J=0;J<Width*Height;++J) Black[J]=0xff000000u;
            }
        }
        FMemory::Memcpy(Base,WindowUHD?"KDABFR03":(SingleUHD?"KDABFR02":"KDABFR01"),8);
        Put(Base+8,Width); Put(Base+12,Height); Put(Base+16,Stride);
        Put(Base+20,Offset); Put(Base+24,Pid); Put(Base+28,1u);
        UE_LOG(LogTemp,Display,TEXT("Optics stream pid=%u width=%u height=%u bytes=%u"),Pid,Width,Height,Total);
        return true;
#else
        return false;
#endif
    }
    ~FOpticalStream() {
#if PLATFORM_WINDOWS
        if(Base) {
            FPlatformAtomics::InterlockedExchange(reinterpret_cast<volatile int32*>(Base+28),0);
            ::UnmapViewOfFile(Base);
        }
        if(Mapping) ::CloseHandle(Mapping);
#endif
    }
    void Pump(FRHICommandListImmediate& RHICmdList,FTextureRenderTargetResource* Source,
            int32 Frame,double Time,FString Meta) {
        TRACE_CPUPROFILER_EVENT_SCOPE(Optics_ReadbackPump);
        while(Count && Pending[Head].Gpu->IsReady()) {
            Release(Pending[Head]);
            Head=(Head+1)%Depth;
            --Count;
        }
        if(Meta.IsEmpty()) return;
        Publish(Base+48,++Requested);
        if(Count==Depth) { Drop(); return; }
        FRead& Read=Pending[(Head+Count)%Depth];
        Read.Time=Time; Read.Frame=Frame; Read.Meta=MoveTemp(Meta);
        if(!Read.Gpu) Read.Gpu=MakeUnique<FRHIGPUBufferReadback>(FName(TEXT("Optics.Pixels")));
        FRDGBuilder Graph(RHICmdList);
        auto* Atlas=RegisterExternalTexture(Graph,Source->GetRenderTargetTexture(),TEXT("Optics.SensorAtlas"));
        if(Atlas->Desc.Extent!=FIntPoint(int32(Width),int32(Height+2*FirstRow))) {
            Graph.Execute(); Drop(); return;
        }
        auto* Packed=Graph.CreateBuffer(FRDGBufferDesc::CreateStructuredDesc(4,CopyWidth*CopyHeight),TEXT("Optics.BGRA"));
        auto* P=Graph.AllocParameters<FPackOpticalAtlasCS::FParameters>();
        P->LinearAtlas=Atlas; P->Packed=Graph.CreateUAV(Packed);
        P->Width=CopyWidth; P->Height=CopyHeight; P->FirstRow=FirstRow;
        TShaderMapRef<FPackOpticalAtlasCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
        FComputeShaderUtils::AddPass(Graph,RDG_EVENT_NAME("Optics.PackSRGB"),Shader,P,
            FIntVector((CopyWidth+15)/16,(CopyHeight+15)/16,1));
        AddEnqueueCopyPass(Graph,Read.Gpu.Get(),Packed,CopyBytes);
        Graph.Execute();
        ++Count;
    }
    void Stop() {
        UE_LOG(LogTemp,Display,TEXT("Optics stream sent=%llu dropped=%llu pending=%u requested=%llu"),Serial,Skipped,Count,Requested);
    }
};

FStreamHandle OpenOpticalStream(int32 Edge) {
    FStreamHandle Handle=MakeShared<FOpticalStream,ESPMode::ThreadSafe>();
    if(!Handle->Open(Edge)) Handle.Reset();
    return Handle;
}

void SubmitOpticalFrame(FStreamHandle Stream,FTextureRenderTargetResource* Source,int32 Frame,double CaptureClock,FString Metadata) {
    ENQUEUE_RENDER_COMMAND(StreamOpticalFrame)(
        [Stream,Source,Frame,CaptureClock,Meta=MoveTemp(Metadata)](FRHICommandListImmediate& List) mutable {
            Stream->Pump(List,Source,Frame,CaptureClock,MoveTemp(Meta));
        });
}
void CloseOpticalStream(FStreamHandle& Stream) {
    if(!Stream) return;
    ENQUEUE_RENDER_COMMAND(StopOpticalStream)(
        [Keep=MoveTemp(Stream)](FRHICommandListImmediate& List) {
            List.ImmediateFlush(EImmediateFlushType::FlushRHIThread);
            Keep->Stop();
        });
}
