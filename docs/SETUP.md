# From checkout to first frame

For playback alone, follow the [gallery instructions](../README.md#watch-without-installing-unreal). For an interactive session use one Windows x64 workstation with a DX12 GPU and a local display. The engine runs offscreen and Python shows the viewer.

## 1. Install the workstation dependencies

* Unreal Engine 5.6 under `C:\Program Files\Epic Games\UE_5.6`. That path is used by the build and capture tools. The project is [Sim/KDABOptics.uproject](../Sim/KDABOptics.uproject).
* Matching Visual Studio 2022 C++ game development tools and Windows SDK for the Unreal Editor target. The clean checkout build used MSVC 14.38.33130 and Windows SDK 10.0.22621.0.
* Cesium for Unreal 2.18.0, the engine plugin used on the capture workstation. Install it for UE 5.6. Avoid loading two copies. Additional enabled plugins are listed in the project descriptor.
* PowerShell, Git, 64-bit Python 3.13 and pip. For recording, transcoding and frame checks install FFmpeg and FFprobe on PATH. The interactive visual viewer uses OpenCV.
* Allow extra local disk for Unreal's compiled modules, derived data, streaming cache and your captures. Use a short local path outside a sync folder if possible.

## 2. Prepare and check a new copy

```powershell
git clone https://github.com/SamuilNikolov/KDABOptics.git C:\src\KDABOptics
Set-Location C:\src\KDABOptics
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python prepare.py
python verify_studio_profile.py
python check_bridge.py
python check_release.py
.\MicaPlex.ps1 -Realistic -Aircraft B739 -PreviewSettings
```

The first preparation creates an ignored `Sim/Config/DefaultEngine.ini` from [Engine.template](../Sim/Config/Engine.template). This isolates machine-specific secrets that Unreal can append to its configuration. Existing settings stay untouched. When the template changes, compare it against your local copy. Preparation checks the map, shader, five circuit files and all local tile references. It never contacts Cesium. The bridge test uses a temporary loopback receiver.

## 3. Compile and run

```powershell
.\build.ps1
.\MicaPlex.ps1 -Offline -Aircraft C172P -Autoplay -Seconds 90
```

The build reruns preparation and creates a checkout-specific directory junction under the local application data folder. This gives the build tools a short path. The target is KDABOpticsEditor, Win64 Development. The map and assets are already included. Skip the historical bootstrap and reimport scripts.

Allow the first shader compilation to finish. Close the viewer with **Esc**. Use a single simulator instance at a time. The [weather guide](../WEATHER.md) and [camera guide](../HYBRID.md) cover controls.

## 4. Add streamed city geometry

Use an ion project with access to Google Photorealistic 3D Tiles, asset 2275207. Confirm the quota first. Supply a scoped read token only to the process. In PowerShell 7 the following prompts without echoing the token or putting its value in command history.

```powershell
$env:CESIUM_ION_TOKEN = Read-Host 'Cesium ion project token' -MaskInput
try {
    python hybrid_ion.py
    .\MicaPlex.ps1 -Realistic -Aircraft A320neo -Autoplay
} finally {
    Remove-Item Env:CESIUM_ION_TOKEN -ErrorAction SilentlyContinue
}
```

The helper checks for a configured value. Only a live load checks access. `KDAB_ION_TOKEN` is a fallback. The original workstation can also resolve its existing project settings asset. No such asset is included here. Keep local logs, caches, settings assets, credentials and private captures outside version control.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Missing modules or wrong project version | Verify the engine, Cesium version and C++ toolchain, then rebuild from this checkout. |
| Missing map or blank startup | Run preparation. Check the default map is `/Game/Maps/Observatory`. Read `Results/WeatherStudio/studio.log` or `hybrid.log` locally. |
| Hybrid view waits on the city | Check token access and network availability. Use `-Offline` without `-Realistic` to isolate local rendering. |
| Port unavailable | Close the other studio or bridge. The studio already owns the control adapter. |
| Uneven six-view playback | Start at `-Edge 768 -CubeSize 768`. The [preview settings](../HYBRID.md#smoother-six-camera-preview) trade additional delay for steadier playback. |
| No archived review page | Extract the release archive from its root. Keep the relative paths under `Results/Overnight`. |

## Verify archived recordings

Download the [release files](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) to a separate folder. Run `python check_release.py --archives C:\KDABDownloads` with the actual folder to verify the main ZIP and any optional downloads against the [committed checksums](metrics/SHA256SUMS.txt). It also checks the paths for the camera data and chapter sources. Extract the main archive and all eight Sensor archives to the checkout root for the complete link check. Use an empty destination for archives if you already have runs with identical names.

```powershell
python review_integrity.py --decode
python chapter_proof.py
```

The gallery verifier expects every optional MKV link to resolve. The chapter check compares decoded video pixels for selected concatenated reels. Some research scripts rewrite tables in Results. Preserve your original archives.

`python package_review.py` is a maintainer tool. It requires the complete gallery, all native recordings and the lidar archive extracted into their original folders. It writes ZIPs and checksums to ignored `dist/`. ZIP metadata can differ across machines. Use the published checksums to verify the original downloads.
