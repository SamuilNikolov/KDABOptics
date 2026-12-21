# Quick navigation

[Current setup and gallery](README.md) · [Download the private review archive](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) · [Interactive controls](HYBRID.md) · [Capture settings](docs/metrics/camera_records.json)

Use the paths below after extracting the archive at the repository root. Older experiments may need to be regenerated.

# KDAB Optics

**Watch the overnight camera trials (`Results/Overnight/Review/index.html`)** · What to watch and how to compare the footage (`Results/Overnight/Review/FieldReview.md`) · [Runway and rooftop controls](HYBRID.md)

Runway and six-camera benchmarks (`Results/Overnight/Review/Benchmarks.md`) · Full arrays (`Results/Overnight/Review/Array.html`) · Lossless sensor recordings (`Results/Overnight/Review/Lossless.html`)

For pixel-level comparisons, use the camera records (`Results/Overnight/Review/camera_records.json`) with the individual recordings named in that file. They identify the sensor region within each video, including offsets in the six-camera layout. The lens and mount table (`Results/Overnight/Review/camera_records.csv`) gives the simulated camera pose, field of view and focal length in pixels. Match a playback frame to its exposure using the serial number in the recording’s `film.json` and the corresponding row of `timestamps.csv`. Repeated serial numbers identify held frames.

The modeled optical center is about 28.38 m above mean sea level, including a 6 m mast. The roof elevation comes from lidar. Mast height, camera alignment and lens response still need independent measurements at MicaPlex.

For a smoother six-camera pass, use the [24 Hz preview setup](HYBRID.md#smoother-six-camera-preview). The timing chart (`Results/Overnight/Review/PreviewTiming.png`) shows the tradeoff between frame age and repeated frames.

For a moving departure in PowerShell, run `.\MicaPlex.ps1 -Realistic -Aircraft B739 -Autoplay`. Wait for terrain to load, then press **2** for a wider view or **R** to replay the pass. For the six independent fisheyes use `.\MicaPlex.ps1 -Realistic -Ring`. Close the first session with **Esc** before starting another. Both use the configured Google 3D Tiles quota through Cesium. Add `-PreviewSettings` to check parameters without streaming or opening the viewer.

**[Open the hybrid rooftop viewer](HYBRID.md)** · Departure gallery (`Results/Hybrid/Focused/Departures.png`)

**[Open the visual weather studio guide](WEATHER.md)** · Inspect the weather renders (`Results/WeatherStudio/Weather1.png`)

For visuals only, run `python weather_studio.py view --panel --seconds 600`. Press **W** to change weather, **[** or **]** to change time, **F** for lens width, **1–6** for one view or **0** for all six. The older experimental workflow below is separate.

An offline Unreal and Cesium testbed for comparing aircraft observations from the MicaPlex roof with separately supplied simulated position reports.

**Airport and fleet, 46 s (`Results/FlightReview/KDAB.mp4`)** · **Fisheye comparison, 30 s (`Results/FieldFilm/FOV.mp4`)** · **Live monitor, 29 s (`Results/Monitor/Control.mp4`)**

Download **KDAB-Review.zip** from the [private release](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0). Extract the archive and open `Results/Overnight/Review/index.html`. The Unreal project is in this repository.

The airport film uses inspection cameras. The fisheye comparison shows six alternative lenses at a single fixed position per shot. Its circles and crops follow the projected aircraft for inspection. The monitor recording shows real-time fisheye images, labels and performance. The analysis runs on raw images before display marks and video compression.

## Start here

Open PowerShell in this directory and run these two commands. The local launcher starts the compiled Unreal 5.6 project offscreen. Leave the terminal open while it runs.

```powershell
python preflight.py
python lab.py --rooftop --demo --monitor
```

Wait for the aircraft to start moving. Press **1–6** to enlarge a camera, **0** for all views, **F** to change field angle and **Tab** to cycle detected tracks. Press **M** for markers and **Space** to hold the display. **Esc** closes the viewer. The default simulation stops after two minutes. Run one instance at a time. For an unattended snapshot replace `--monitor` with `--save-monitor`.

For the Cessna on final, start the following run after the first one ends. **A** switches all six cameras between named arrangements. The narrow approach views are cameras 0 and 5, on keys 1 and 6.

```powershell
python lab.py --rooftop --roof-layout approach --start 229 --demo --monitor
```

Add `--mast-height 6` to test a higher simulated mount, `--clouds scattered` for synthetic weather, or `--seconds 600` for ten minutes. The monitor uses cached scenery and a 12 Hz target. Its image age and achieved throughput depend on the computer and selected settings.

## What to inspect

- Airport and fleet contact sheet (`Results/FlightReview/FilmSheet.png`) covers the MicaPlex, runway, ramp, terminal, C172P, DA42, DA62, A320neo and 737-900. Aircraft variants and paint are visual proxies.
- Thirteen fields of view (`Results/Physical/Fields.png`) compare the same aircraft and times at +25° tilt. 135° and 140° were nearly tied. Geometric coverage (`Results/Physical/Coverage.png`) shows why going much narrower leaves gaps. Whole circuits (`Results/Airport/Projected.png`) measure projected size before occlusion.
- Five camera layouts (`Results/Airport/Layouts.png`) separate takeoff, climb, downwind, final, rollout and taxi. Sky map (`Results/Airport/Sky.png`) shows where two views provide extra detail. Haze (`Results/Mast/Haze.png`) compares two weather settings.
- Final approach (`Results/Mast/Approach.png`) shows why a dedicated lens helps. The 30° pair recovered 73 of 75 two-view observations on final. The 135° and 190° rings missed all 75 in the same conditions. The approach arrangement lost all downwind observations in that schedule.
- Why range matters (`Results/Mast/Limits.png`) separates image tracking from alert sensitivity. Those 73 observations produced zero supported alerts in the 60 simulated 40 m report-shift tests on final. The 1.5° gate was larger than the expected angular difference.
- Lens response and noise (`Results/Physical/Stress.png`) use synthetic sensor characteristics. These controlled tests use 1536 px sources unless labeled otherwise. The faster live defaults use 1024 px sources and no added blur or noise.
- Adaptive filter (`Results/Adaptive/Comparison.png`) compares the original detector with an experimental option for noisy images. Check the processing time against the 83.3 ms interval at 12 Hz. Live timing (`Results/Sync/Review.png`) shows a separate check with external camera and aircraft commands.

## Connect an application

The lab listens only on this computer. Remove `--demo` to provide your own simulated reports. Read the [integration guide](README.md#live-controls) before changing simulated positions. Aircraft poses use longitude, latitude, **ellipsoidal** height in metres and heading, pitch and roll in degrees. Heading is the yaw angle clockwise from true north. Position reports never move aircraft.

| Interface | Purpose |
|---|---|
| UDP 127.0.0.1 port 49008 | Unreal scene commands. Use the HTTP bridge when you need coordinated input validation and timestamps. |
| [Live vision](http://127.0.0.1:49009/v1/vision) | Tracks, alerts, image age and monitoring epoch |
| [Realized calibration](http://127.0.0.1:49009/v1/vision/calibration) | Current optical axes and sensor positions |
| [Six-camera image](http://127.0.0.1:49009/v1/vision/atlas.png) | Unannotated snapshot while the lab is running |
| [Local MCP](README.md#local-mcp) | Camera, replay, aircraft, weather and report commands for a local client |

## Research limits

The roof height is lidar-derived and the mast position is estimated. Local Cesium 3D Tiles combine terrain, orthophotography, reconstructed buildings and modeled vegetation. The flight paths are synthetic, and the stock aircraft artwork is adapted. The DA62 stands in for the earlier DA52. The tracker uses independent image proposals but acquires identities using initial nominal reports. A measured target does not establish that its identity or range was independently verified.

The study reuses one airport and five simulated routes. The numerical results describe these settings and clips only. Field validation requires surveyed optics, recorded physical imagery, clock calibration and an independent evaluation set. No live surveillance transmissions or external feeds are enabled.

[Detailed instructions, sources and assumptions](README.md) · [Unreal project](Sim/KDABOptics.uproject)
