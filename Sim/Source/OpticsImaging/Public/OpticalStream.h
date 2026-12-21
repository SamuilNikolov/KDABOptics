#pragma once
#include "CoreMinimal.h"
class FOpticalStream;
class FTextureRenderTargetResource;
using FStreamHandle=TSharedPtr<FOpticalStream,ESPMode::ThreadSafe>;
OPTICSIMAGING_API FStreamHandle OpenOpticalStream(int32 Edge);
OPTICSIMAGING_API void SubmitOpticalFrame(FStreamHandle Stream, FTextureRenderTargetResource* Source,
        int32 Frame, double CaptureClock, FString Metadata);
OPTICSIMAGING_API void CloseOpticalStream(FStreamHandle& Stream);
