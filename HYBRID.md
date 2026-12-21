# KDAB | MicaPlex runway views

[Download the recorded gallery](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) · [Build the project](docs/SETUP.md)

## Open a departure

For the latest visual settings choose one of these PowerShell commands. The first uses two fixed 16:9 rectilinear cameras at 1280 × 720. The second uses six 1024 × 1024 equisolid fisheyes at 190° with 18° upward tilt. Each camera uses its own viewpoint. Target rates are 45 and 30 updates per second respectively. Actual delivery depends on scene load, recording and hardware. See the [measured trials](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) for individual settings.

```powershell
.\MicaPlex.ps1 -Realistic -Aircraft B739 -Autoplay
.\MicaPlex.ps1 -Realistic -Ring
```

With `-Autoplay` the departure starts seven seconds before the framed instant once the city has loaded. Omit it to inspect a still. The ring runs continuously. Use **1** and **2** for the primary and context lenses, **1–6** in ring mode, **0** for the array and **Esc** before switching configurations. **F** changes the primary lens in a paired view and the whole ring in ring mode. **R** repeats the last three seconds leading to a departure and continues flying. **P** resets to the framed instant.

* Set `-PrimaryField 6 -ContextField 20` to change the paired angles in degrees. In ring mode use `-Field` and `-Tilt`.
* Use `-Sensor 4:3`, `1:1` or `16:9` with `-Edge 512`, `768`, `1024`, `1280` or `1536`. Use `-Projection rectilinear`, `equidistant`, `equisolid` or `stereographic`. Fit the angle to the width or diagonal with `-Fit width` or `-Fit diagonal`. Fisheyes also accept `-Fit circle`. Rectilinear angles stop at 155°.
* Use `-PreviewSettings` for a dry run without terrain requests. `-Realistic` needs the hybrid site. For the original local site use `.\MicaPlex.ps1 -Offline`.

The enhanced paired viewer uses smaller outer shoots on 479 nearby tree crowns and a distance-filtered texture on the local terrain. Compare the original frames (<code>Results/Overnight/Review/Site.html</code>) or watch individual changes during takeoff (<code>Results/Overnight/Review/Field.mp4</code>). The two effects were tested separately in these clips. The six-camera profile retains the lighter tree geometry.

## Choosing the ring geometry

The realistic viewer starts at a fog density of 0.0018 for scattered clouds and 0.00075 for clear skies. Use `-FogDensity 0.0036` to reproduce the earlier, hazier setting. These values are Unreal rendering controls. An actual visibility distance would require calibration against rooftop observations.

Compare the 737 at three distances (<code>Results/Overnight/Review/DaylightB739.png</code>) · Cessna comparison (<code>Results/Overnight/Review/DaylightC172P.png</code>) · Moving passes (<code>Results/Overnight/Review/Daylight.mp4</code>)

### Lens choice and coverage

Compare six lenses in one direction (<code>Results/Overnight/Review/LensGrid.mp4</code>) or play all six simultaneous feeds from each test (<code>Results/Overnight/Review/Array.html</code>). The comparison uses the 318° camera from each run and preserves the pixels from each sensor. The full rigs replayed the same 737 pass independently. The difference between earliest and latest exposure in the comparison was 55 ms at p95 and 66 ms at most.

For double coverage of the sky and more aircraft pixels, start with the first setting. To prioritize overlap in three views, try the second. Run one at a time.

```powershell
.\MicaPlex.ps1 -Realistic -Ring -Edge 768 -CubeSize 768 -Projection equidistant -Field 145 -Tilt 25 -FogDensity 0.0036
.\MicaPlex.ps1 -Realistic -Ring -Edge 768 -CubeSize 768 -Projection stereographic -Field 180 -Tilt 17 -FogDensity 0.0036
```

The 145° setup covered every sampled sky direction at least twice. Its best complete view of the aircraft had a median span of 22.5 px at 28.46 updates/s. The 180° setup covered those directions at least three times, with a 20.0 px median span at 29.42 updates/s. A wider rectangular sensor with 108° rectilinear optics gave 30.9 px but missed the zenith. Those figures describe one pass and projected geometry. They exclude occlusion, haze and how many details remain visible through the optics.

### Sunlight in the fisheye

Use `-SunStops` to raise the brightness of the visible solar core by up to eight stops. The shader limits the boost to bright rays near the solar direction and checks scene depth. Use `-ScatterPercent` to mix in a broader blur before tone mapping, from 0 to 2.5 percent. Both controls default to zero and need `-Realistic`. These are sensitivity tests. Calibrate them against the actual camera and its exposure before treating their output as a physical measurement.

```powershell
.\MicaPlex.ps1 -Realistic -Ring -Tilt 12 -Hz 45 -FogDensity 0.0036 -SunStops 6 -ScatterPercent 1.2
```

The four-camera comparison (<code>Results/Overnight/Review/SunField.png</code>) shows the same sun at different positions on each sensor. Play the five tests (<code>Results/Overnight/Review/SolarResponse.mp4</code>) or inspect the raw measurements (<code>Results/Overnight/Review/sun_field.csv</code>). The crops keep native pixel scale. The count of pixels near saturation is sensitive to the angle and position of the disk on each sensor.

### Cloud structure and drift

Try `-Realistic -CloudStudy 6` for a closer cloud field with more small-scale structure, or `-Realistic -CloudStudy 7` for a more open layout. The default is 0. Clouds use Unreal volumetric materials. Compare the runway-facing pair (<code>Results/Overnight/Review/Cumulus.mp4</code>) and the 190° camera (<code>Results/Overnight/Review/CloudDome.mp4</code>).

For the 190° field, study 6 preserved substantially more texture than the reference and delivered 28.90 complete six-camera updates/s during the recorded pass. In a sample of 17,000 sky directions, compensating for the configured wind reduced the endpoint brightness error from 2.65 to 0.19 gray levels after filtering for detail. Wind measurements (<code>Results/Overnight/Review/dome_check.csv</code>) and brightness differences along the midpoints between adjacent views (<code>Results/Overnight/Review/dome_seams.csv</code>) describe the synthetic sky. Neither measures agreement with a physical camera.

## Smoother six-camera preview

For a steady view of a passing aircraft, try the 768-pixel ring at a 24 Hz preview rate. The camera feed can run up to 60 Hz. The viewer waits for a frame to be at least 75 ms old and keeps a spare exposure when possible. It repeats the last frame if the queue empties. It never invents intermediate frames. Omit both `-PlayoutHz` and `-ReserveFrame` to see the newest available frame immediately.

```powershell
.\MicaPlex.ps1 -Realistic -Ring -Edge 768 -CubeSize 768 -Hz 60 -PlayoutHz 24 -DelayMs 75 -ReserveFrame
```

Across three eight-second runs with each setting, the 75 ms reserve setup held 1 of 578 preview steps (0.17%). The standard 90 ms setting held 33 of 579 (5.70%). The reserve setup produced 23.95 fresh frames per second. The tradeoff was an increase in 95th-percentile frame age from 134 to 146 ms. The test measured capture through preview composition, including credits. Monitor refresh and window presentation add further delay. These were separate live replays with both the delay and queue policy changed. The viewer also includes a newer parking surface.

For more detail with slower updates, try `.\MicaPlex.ps1 -Realistic -Ring -Edge 1024 -CubeSize 1024 -Hz 30 -PlayoutHz 20 -DelayMs 125 -ReserveFrame`. Across three runs this delivered 20.00 fresh frames per second with no repeats in 483 steps and a 215 ms frame age at p95. The 145 ms standard setup held 7 of 482 steps with a 200 ms age at p95.

View all measured traces (<code>Results/Overnight/Review/PreviewTiming.png</code>) · Compare preview settings (<code>Results/Overnight/Review/preview_summary.csv</code>)

### Earlier timing estimates

In two six-camera timing runs at 768 pixels, a 24 Hz clock replayed against the recorded arrival times repeated 12.62% and 6.04% of frames with immediate display. The 90 ms delay reduced those estimates to 0.07% and 0.14%. The mean of the three 95th-percentile frame ages in each run rose from about 114 ms to 120 and 124 ms respectively. These estimates use 16 clock phases and exclude display hardware, viewer overhead and the extra scenery in the enhanced profile. Inspect the clock simulation (<code>Results/Overnight/Review/display_timing.csv</code>) and the measured delivery times (<code>Results/Overnight/Review/delivery.csv</code>).

## Earlier comparison settings

The earlier six-view Python setup is below. Use one viewer at a time. This starts the KDABOptics UE 5.6 runtime offscreen, then displays the camera stream and sliders. The saved Observatory map opens offline. The hybrid city is created only for a session with `--hybrid`.

```powershell
python weather_studio.py view --hybrid --subject B739 --mast 6 --panel --seconds 600 --cube 1280 --edge 1280 --hour 20.5 --preset scattered --coverage .62 --fog-density .0028
```

The viewer starts paused with the aircraft framed. Wait for terrain and lighting to settle. Internet and an existing Cesium ion project token authorized for Google Photorealistic 3D Tiles are needed. Streaming counts toward the account quota. No subscription is purchased. The launcher can use the existing local project token or a process-scoped `CESIUM_ION_TOKEN`. It does not add that credential to the new map. Omit `--hybrid` for the older offline environment.

| Key | Action |
| --- | --- |
| 1 / 2 | Inspection lens / 24° context lens |
| 3–6 / 0 | Fisheye cameras / full array |
| R / P | Play from three seconds earlier / pause at the departure |
| Space | Pause or resume traffic |
| W / [ / ] | Change weather / move time in half-hour increments |
| F | Cycle the primary angle in subject mode or the ring angle in array mode |
| S / Esc | Save the six views with credits / exit |

Change `--subject` to `C172P`, `DA42`, `DA62`, `A320neo` or `B739`. The DA62 stands in for the DA52. The two inspection lenses stay pointed at their original angles when the aircraft moves. Omit the subject for the regular six-fisheye rig. The live viewer assumes a 6 m mast above the estimated 22.38 m MSL roof at 29.18364° N, 81.04348° W. Cameras sit on a 12 cm radius. The deployed physical mast height is unknown. The lens response is illustrative and can be disabled in the viewer with `--ideal`.

## Scene construction

* The local airport uses USGS terrain, imagery and lidar, modeled pavement, parked aircraft, campus structures and synthetic foliage. The airport edge follows a 30-point polygon in the site's east, north and up coordinate system. Google Photorealistic 3D Tiles stream through Cesium outside the cut. The local terrain slopes below the outside mesh over a short overlap.
* The inspection mode requests additional detail around the ends of the two departure sight lines. These extra Cesium viewpoints only control streaming. Every runway image still comes from the rooftop. Distant trees in Google imagery remain reconstructed surfaces. Local trees have clustered leaves and irregular crowns. Their shapes are procedural.
* The 414 local, 2,770 southern and 2,244 outer crowns use 112, 37 and 17 clusters per tree respectively. The nearby lights, poles and vegetation are separate from the streaming city. Local material reflectance is adjusted in linear space. Original textures and the offline scene are preserved.
* Rain and snow are near-camera particles combined with distance haze. The blur uses a nominal 6.4 mm sensor at f/5.6 and a shutter near 1/500 s for the long lenses. These assumptions can be changed in `Sim/Shaders/Fisheye.usf`. The enhanced profile adds surface shading during precipitation. Water depth and accumulation are not simulated.
* The five captions come from the aircraft replay. No recognition is performed. Crops use the middle of each circular lens, so the displayed field is narrower than the named lens field. Inspect the original images at full size. The labelled panels are comparisons of separate instants.
* The perimeter tests check distances inside the cut, camera transforms and repeatable replay timing. They do not establish surveyed accuracy. Google mesh detail, building outlines, imagery dates, lighting and surface elevations can differ along the join. Snow is a synthetic stress condition. The atmospheric model and lens blur are not calibrated against a physical instrument.

## Reproduce the review

```powershell
python weather_studio.py runway --hybrid --light-check --cube 1280 --edge 1280 --seconds 1100 --hour 20.5 --preset scattered --coverage .62 --fog-density .0028 --city-error 16
python verify_hybrid.py Focused
python runway_gallery.py Focused
python review_sheet.py
```

The first command saves the aircraft views in `Results/Hybrid/Focused` and reuses the same loaded scene for the lighting check and elevated views in `Results/Hybrid/Survey`. Loading time depends on the network, cache and GPU. The check compares the replay with the existing `Results/Hybrid/Local` baseline. The viewer targets a 12 Hz stream. The renderer can run slower during tile loads or scene changes.

To regenerate the inset from the existing local scenic assets run `python hybrid_site.py`, `python hybrid_grove.py` and `python hybrid_materials.py` in that order. To rebuild changes to the standalone runtime use `.\build.ps1`. See [weather controls](WEATHER.md) for presets and local endpoints. Keep the credit lines with exported images. See the [Cesium setup guide](https://cesium.com/learn/unreal/unreal-photorealistic-3d-tiles/) and [Google Maps attribution requirements](https://developers.google.com/maps/documentation/tile/policies).
