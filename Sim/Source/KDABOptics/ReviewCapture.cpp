#include "ReviewCapture.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Misc/CommandLine.h"
#include "Misc/ScopeExit.h"
#include "UnrealClient.h"
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
#endif

int32 UReviewCapture::TransferFrame(UTextureRenderTarget2D* Target, const FString& Key, int32 Index) {
#if PLATFORM_WINDOWS && WITH_EDITOR
    if(!IsInGameThread() || !Target || Index<0 || Index>20000 ||
       !FParse::Param(FCommandLine::Get(),TEXT("OpticsReviewFrames")) ||
       !FParse::Param(FCommandLine::Get(),TEXT("RenderOffscreen")) ||
       !FParse::Param(FCommandLine::Get(),TEXT("unattended"))) return -1;
    if(Key.Len()!=12) return -1;
    for(TCHAR C:Key) if(!FChar::IsHexDigit(C)) return -1;
    const int32 X=Target->SizeX, Y=Target->SizeY;
    if(!((X==2560 && Y==1440) || (X==1536 && Y==864)) || Target->GetFormat()!=PF_FloatRGBA) return -1;
    static_assert(sizeof(FFloat16Color)==8,"Review requires RGBA16F");
    const int32 Bytes=X*Y*8;
    const FString Name=TEXT("Local\\KDABReview1_")+Key;
    HANDLE Handle=::OpenFileMappingW(FILE_MAP_WRITE,0,*Name);
    if(!Handle) return -1;
    ON_SCOPE_EXIT { ::CloseHandle(Handle); };
    uint8* Base=static_cast<uint8*>(::MapViewOfFile(Handle,FILE_MAP_WRITE,0,0,256+Bytes*2));
    if(!Base) return -1;
    ON_SCOPE_EXIT { ::UnmapViewOfFile(Base); };
    if(FMemory::Memcmp(Base,"KDABRV01",8)!=0 || *reinterpret_cast<int32*>(Base+8)!=X ||
       *reinterpret_cast<int32*>(Base+12)!=Y) return -1;
    volatile int32* Published=reinterpret_cast<volatile int32*>(Base+64);
    volatile int32* Released=reinterpret_cast<volatile int32*>(Base+128);
    const int32 Count=FPlatformAtomics::InterlockedCompareExchange(Released,0,0);
    if(*Published!=Index || Count<0 || Count>Index) return -1;
    if(Index-Count>=2) return 0;
    auto* Tex=Target->GameThread_GetRenderTargetResource();
    TArray<FFloat16Color> Buffer;
    FReadSurfaceDataFlags Flags(RCM_MinMax);
    Flags.SetLinearToGamma(false);
    if(!Tex || !Tex->ReadFloat16Pixels(Buffer,Flags) || Buffer.Num()!=X*Y) return -1;
    FMemory::Memcpy(Base+256+(Index%2)*Bytes,Buffer.GetData(),Bytes);
    FPlatformAtomics::InterlockedExchange(Published,Index+1);
    return 1;
#else
    return -1;
#endif
}
