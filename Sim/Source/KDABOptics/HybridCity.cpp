#include "OpticsFeed.h"
#include "Cesium3DTileset.h"
#include "Cesium3DTilesetLoadFailureDetails.h"
#include "CesiumGeoreference.h"
#include "CesiumCameraManager.h"
#include "CesiumCartographicPolygon.h"
#include "CesiumPolygonRasterOverlay.h"
#include "CesiumCreditSystem.h"
#include "CesiumUtility/CreditSystem.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Engine/World.h"

bool AOpticsFeed::BeginHybrid() {
    if(!Manager.IsValid() || !Geo.IsValid() || !Terrain.IsValid()) return false;
    const FString Secret=FPlatformMisc::GetEnvironmentVariable(TEXT("KDAB_ION_TOKEN"));
    if(Secret.IsEmpty()) return false;
    FString Raw;
    TSharedPtr<FJsonObject> Mask;
    const FString File=FPaths::ProjectContentDir()/TEXT("KDABTiles/Hybrid/mask.json");
    if(!FFileHelper::LoadFileToString(Raw,*File) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Raw),Mask) || !Mask.IsValid()) return false;
    TArray<FVector> Points;
    for(auto& Row:Mask->GetArrayField(TEXT("vertices"))) {
        auto& V=Row->AsArray();
        if(V.Num()!=2) return false;
        const FVector P(V[0]->AsNumber()*100.,-V[1]->AsNumber()*100.,0.);
        if(P.ContainsNaN()||P.Size()>400000) return false;
        Points.Add(P);
    }
    if(Points.Num()<3) return false;
    FActorSpawnParameters Params;
    Params.Owner=this;
    Params.ObjectFlags=RF_Transient;
    Params.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
    auto* Border=GetWorld()->SpawnActor<ACesiumCartographicPolygon>(ACesiumCartographicPolygon::StaticClass(),FTransform::Identity,Params);
    if(!Border) return false;
    Border->GlobeAnchor->SetGeoreference(Geo.Get());
    Border->Polygon->SetSplinePoints(Points,ESplineCoordinateSpace::World,false);
    Border->Polygon->SetClosedLoop(true,false);
    for(int i=0;i<Points.Num();i++) Border->Polygon->SetSplinePointType(i,ESplinePointType::Linear,false);
    Border->Polygon->UpdateSpline();
    double MaxError=0.;
    for(int i=0;i<Points.Num();i++) {
        const auto P=Border->Polygon->GetLocationAtSplinePoint(i,ESplineCoordinateSpace::World);
        const auto L=Geo->TransformUnrealPositionToLongitudeLatitudeHeight(P);
        MaxError=FMath::Max(MaxError,FVector::Distance(Points[i],Geo->TransformLongitudeLatitudeHeightPositionToUnreal(L)));
    }
    if(MaxError>.1) return false;
    Params.bDeferConstruction=true;
    auto* Tiles=GetWorld()->SpawnActor<ACesium3DTileset>(ACesium3DTileset::StaticClass(),FTransform::Identity,Params);
    if(!Tiles) return false;
    City=Tiles;
    SteadySite=FParse::Param(FCommandLine::Get(),TEXT("OpticsSteadySite"));
    CityCredits=Terrain->ResolveCreditSystem();
    if(!CityCredits.IsValid()) return false;
    CityFailure=OnCesium3DTilesetLoadFailure.AddWeakLambda(this,[this](const FCesium3DTilesetLoadFailureDetails& D) {
        if(D.Tileset.Get()==City.Get()){
            UE_LOG(LogTemp,Error,TEXT("Hybrid Google tiles failed HTTP=%d"),D.HttpStatusCode);
            if(LabSeconds>0) FPlatformMisc::RequestExit(false);
        }
    });
    Tiles->SetGeoreference(Geo.Get());
    Tiles->SetCameraManager(Manager.Get());
    Tiles->SetCreditSystem(CityCredits.Get());
    Tiles->SetTilesetSource(ETilesetSource::FromCesiumIon);
    Tiles->SetIonAssetID(2275207);
    Tiles->SetIonAccessToken(Secret);
    Tiles->ShowCreditsOnScreen=true;
    Tiles->PreloadSiblings=false;
    Tiles->ForbidHoles=false;
    Tiles->MaximumCachedBytes=512ll*1024*1024;
    Tiles->MaximumSimultaneousTileLoads=24;
    Tiles->SetCreatePhysicsMeshes(false);
    Tiles->SetCreateNavCollision(false);
    Tiles->SetEnableOcclusionCulling(false);
    Tiles->SetIgnoreKhrMaterialsUnlit(true);
    Tiles->SetGenerateSmoothNormals(true);
    float SSE=12.f;
    FParse::Value(FCommandLine::Get(),TEXT("CityError="),SSE);
    Tiles->SetMaximumScreenSpaceError(FMath::Clamp(SSE,2.f,32.f));
    auto* Material=LoadObject<UMaterialInterface>(nullptr,TEXT("/CesiumForUnreal/Materials/Instances/MI_CesiumThreeOverlaysAndClipping.MI_CesiumThreeOverlaysAndClipping"));
    if(!Material) return false;
    Tiles->SetMaterial(Material);
    auto* Cut=NewObject<UCesiumPolygonRasterOverlay>(Tiles,TEXT("AirfieldMask"));
    Cut->Polygons.Add(TSoftObjectPtr<ACesiumCartographicPolygon>(Border));
    Cut->ExcludeSelectedTiles=true;
    Cut->SetMaximumTextureSize(2048);
    Cut->SetMaximumScreenSpaceError(1.);
    Tiles->AddInstanceComponent(Cut);
    Tiles->FinishSpawning(FTransform::Identity);
    if(!Cut->IsRegistered()) Cut->RegisterComponent();
    Cut->Activate(true);
    if(Tiles->ResolveGeoreference()!=Geo.Get() || Terrain->ResolveGeoreference()!=Geo.Get()
        || Tiles->ResolveCameraManager()!=Manager.Get()) return false;
    UE_LOG(LogTemp,Display,TEXT("Hybrid initialized asset=2275207 polygon=%d maxRoundTrip_cm=%.7f SSE=%.1f"),Points.Num(),MaxError,SSE);
    return true;
}

void AOpticsFeed::UpdateHybrid() {
    const double Now=FPlatformTime::Seconds();
    // All six Cesium streaming frusta use Eyes[0] as a common anchor and
    // fixed orientations. Heading and weather only invalidate the sensor cache.
    // Keep fully loaded tile visibility and the matching credit snapshot while
    // stationary. A changed origin must recover dynamic LOD before settling.
    if(SteadySite) {
        const bool Valid=Eyes[0].IsValid() && ViewIds.Num()>=6;
        const FVector Current=Valid?Eyes[0]->GetActorLocation():FVector::ZeroVector;
        if(!Valid || !SiteAnchor.Equals(Current,.01)) {
            SiteAnchor=Current;
            SiteSince=-1.;
            if(SiteSettled) {
                City->SuspendUpdate=false;
                SiteSettled=false;
                HybridReady=false;
                LastCityCheck=Now;
                LoadedFrames=0;
                return;
            }
        }
        if(SiteSettled) return;
    }
    if(Now-LastCityCheck<.35) return;
    LastCityCheck=Now;
    TInlineComponentArray<UStaticMeshComponent*> Meshes;
    City->GetComponents(Meshes);
    CityVisible=0;
    for(auto* C:Meshes) if(C->IsRegistered()&&C->IsVisible()&&C->GetStaticMesh()) ++CityVisible;
    if(CityCredits.IsValid()) {
        const auto& Credit=CityCredits->GetExternalCreditSystem();
        if(Credit) {
            FString Updated;
            for(const auto& Item:Credit->getSnapshot().currentCredits){
                const auto& Markup=Credit->getHtml(Item);
                const FString Html=UTF8_TO_TCHAR(Markup.c_str());
                if(!Html.IsEmpty()) {
                    if(!Updated.IsEmpty()) Updated+=TEXT(" | ");
                    Updated+=Html;
                }
            }
            if(!Updated.IsEmpty()&&Updated.Len()<4096) CityAttribution=Updated;
        }
    }
    const float Loaded=City->GetLoadProgress();
    bool Complete=CityVisible>0 && Loaded>=99.99f;
    if((CityLast!=CityVisible && Now-LastCityRefresh>1.35) || (Complete && !HybridReady)){
        HaveBackground=false;CubeValid=0;LoadedFrames=0;
        for(auto& K:PlateKeys) K.Fov=0;
        LastCityRefresh=Now;
        CityLast=CityVisible;
        UE_LOG(LogTemp,Display,TEXT("Hybrid refresh visible=%d progress=%.3f credits=%d"),CityVisible,Loaded,CityAttribution.Len());
    }
    HybridReady=Complete;
    if(SteadySite) {
        if(!Complete || CityVisible!=CityLast || LoadedFrames<24 || CityAttribution.IsEmpty() ||
           !Eyes[0].IsValid() || ViewIds.Num()<6 || Now-LastCityRefresh<.8) SiteSince=-1.;
        else if(SiteSince<0.) SiteSince=Now;
        else if(Now-SiteSince>=1.5) {
            City->SuspendUpdate=true;
            SiteSettled=true;
        }
    }
}
void AOpticsFeed::DescribeHybrid(TSharedRef<FJsonObject> Frame) const {
    if(SteadySite) Frame->SetBoolField(TEXT("site_settled"),SiteSettled);
    Frame->SetNumberField(TEXT("google_progress"),City->GetLoadProgress());
    Frame->SetNumberField(TEXT("google_meshes"),CityVisible);
    Frame->SetStringField(TEXT("map_credits"),CityAttribution);
    Frame->SetBoolField(TEXT("hybrid_ready"),HybridReady && CityVisible==CityLast && LoadedFrames>=24);
}
