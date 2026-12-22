# KDAB Optics

A real-time, visual simulation of Daytona Beach International Airport from the MicaPlex research park. Watch a departure through a fixed runway lens, switch to six independent rooftop views, or drive aircraft and cameras from a local application.

![Simulated departure from MicaPlex with the runway in view](docs/Rooftop.png)

[Download the recordings](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) · [Build and run](docs/SETUP.md) · [Camera controls](HYBRID.md) · [Weather](WEATHER.md) · [Live inputs](docs/RUNTIME.md) · [Benchmarks](docs/BENCHMARKS.md) · [Data sources](docs/SOURCES.md)

## Optical recognition research

[Run the visual tracker](docs/RECOGNITION.md) · [Experiments and limits](docs/AIRWATCH_RESULTS.md) · [Machine-readable scores](docs/metrics/airwatch)

[Held-out weather results](docs/WEATHER_RESEARCH.md#held-out-results) · [Portable CPU benchmark](docs/WEATHER_RESEARCH.md#portable-classifier-timing). The guarded system classified 95.18% of primary exposures correctly in two unseen simulated weather conditions. Secondary identification remains unreliable, including a sustained DA62 to DA42 error.

The optional Python tracker uses the calibrated rooftop footage to find motion, classify binary aircraft outlines and compare independently measured bearings with timestamped reports. The included models run locally. The research results cover simulated aircraft only.

## Watch without installing Unreal

**Short downloads** · [Runway film, 12.7 MB](https://github.com/SamuilNikolov/KDABOptics/releases/download/v1.0.0/Rooftop.mp4) · [Lens grid, 2 MB](https://github.com/SamuilNikolov/KDABOptics/releases/download/v1.0.0/LensGrid.mp4) · [Scene comparison, 27.4 MB](https://github.com/SamuilNikolov/KDABOptics/releases/download/v1.0.0/RoofPair.mp4)

Download **KDAB-Review.zip** from the [private release](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0). Extract the entire archive into a short path such as `C:\KDABReview`. Open `Results\Overnight\Review\index.html` locally. No engine, API key or tile streaming is required for playback.

| Start with | What to look for |
| --- | --- |
| `Rooftop.mp4` | Five runway passes in 90 seconds. A 737-900ER, A320neo, DA42, C172P and DA62 appear in that order. |
| `RoofPair.mp4` | Earlier and revised simulations of the same flight paths. Look at the engine inlets, shadows, roofs and tree line. |
| `LensGrid.mp4` | One bearing across six separately recorded configurations. |
| `Array.html` | Synchronized feeds from six optical centers within each recording. |
| `Conditions.mp4` and `Precipitation.mp4` | Daylight, haze, low sun, overcast, rain, storms and synthetic snow. |
| `FieldReview.md` | Viewing guide, comparison limits and the field measurements needed next. |

The main archive contains the full MP4 gallery, original live MP4 takes, camera records, timing tables and HTML pages. The eight optional **Sensor-*.zip** files supply the lossless MKV downloads linked from `Lossless.html`. Extract those into the same root. **KDAB-Lidar.zip** is for rebuilding terrain and site geometry. It is unnecessary for playback or the supplied scene.

## Run the simulation

The tested environment uses Windows x64, Unreal Engine **5.6.1**, Cesium for Unreal **2.18.0**, Python **3.13** and DX12. Follow [the setup guide](docs/SETUP.md) for compiler requirements, the local build and private ion configuration. These commands run from the repository root after setup. Close each viewer with **Esc** before opening another.

```powershell
# Validate a lens setup without launching Unreal or streaming tiles
.\MicaPlex.ps1 -Realistic -Ring -Projection stereographic -Field 180 -Tilt 17 -Edge 768 -PreviewSettings

# Run the local terrain scene without ion
.\MicaPlex.ps1 -Offline -Aircraft C172P -Autoplay

# Stream the surrounding city through your own Cesium ion project
.\MicaPlex.ps1 -Realistic -Aircraft B739 -Autoplay
.\MicaPlex.ps1 -Realistic -Ring -Projection stereographic -Field 180 -Tilt 17 -Edge 768 -CubeSize 768
```

Use **1–6** to select a camera, **0** to see the array, **W** to cycle weather and **[** or **]** to move time in half-hour increments. Streaming draws on your account's quota. The visual launcher runs without an image recognition service.

## What the measurements support

| Recorded configuration | Delivered updates/s | Frame age p95 | Repeated frames at 30 fps |
| --- | ---: | ---: | ---: |
| 1280 × 720 runway | 37.78 | 70.5 ms | 0 / 2,705 |
| 1536 × 864 runway | 35.78 | 76.5 ms | 4 / 1,082 |
| Six sensors, 768 pixels wide | 28.56 sets | 93.1 ms | 180 / 2,706 |

Use the 720p lens for runway detail. For sky coverage, start with the six 180° stereographic views tilted up 17°. Every sampled sky direction fell inside at least three lenses geometrically. A full 737 spanned only about 20 pixels in the best view at the median of that pass. The two configurations were measured separately. See [methods, limitations and individual runs](docs/BENCHMARKS.md).

## What is modeled

The airport combines a local Cesium tileset, USGS elevation and imagery, lidar-derived buildings, modeled pavement and procedural vegetation. In hybrid mode a polygon cuts out the airport from the surrounding Google Photorealistic 3D Tiles. The nominal optical center is 29.18364° N, 81.04348° W at about 28.38 m MSL, including an assumed 6 m mast. The DA62 stands in for the requested DA52. Liveries, tree crowns, pavement, optical response and weather are approximations.

No paired recording from the physical rooftop was available. The imagery has **no field-validated claim of equivalence**. Use this testbed for simulation and engineering research only. Its geometry, trajectories and weather are unsuitable for navigation or operational decisions.

## Find the implementation

| Location | Purpose |
| --- | --- |
| [Sim](Sim) | Unreal project, Observatory map, local content, C++ runtime and GPU shaders |
| [Data](Data) · [SourceAssets](SourceAssets) | Georeference, rig, aircraft geometry, source notices, articulation and flight circuits |
| [Runtime guide](docs/RUNTIME.md) | Capture pipeline, coordinate conventions, HTTP and UDP controls, frame alignment |
| [Measurement tables](docs/metrics) | Native camera parameters, per-pass timings, geometry checks and recording inventories |
| [Repeat a recording](docs/RUNTIME.md#repeat-a-recorded-configuration) | Inspect the 13 saved configurations offline or record an individual pass |
| [Research reference](REFERENCE.md) | Earlier experiments, optional analysis tools and detailed API notes. Some paths refer to historical local outputs. |
| [Setup and verification](docs/SETUP.md) | Fresh checkout, checks, troubleshooting and recording archives |

Keep attribution visible in exported imagery. Review the [source and redistribution notes](docs/SOURCES.md) before sharing artifacts.
