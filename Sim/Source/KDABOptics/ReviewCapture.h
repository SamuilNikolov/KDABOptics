#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "ReviewCapture.generated.h"

// Offline inspection only. Never invoked by the optical measurement stream.
UCLASS()
class KDABOPTICS_API UReviewCapture : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    // 1 = copied, 0 = both slots busy, -1 = invalid run or readback.
    UFUNCTION(BlueprintCallable, Category="Optics")
    static int32 TransferFrame(class UTextureRenderTarget2D* Target, const FString& Key, int32 Index);
};
