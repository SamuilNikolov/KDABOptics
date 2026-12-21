# Runtime and camera integration

[Setup](SETUP.md) · [Controls](../HYBRID.md) · [Weather](../WEATHER.md) · [Full API notes](../REFERENCE.md#live-controls)

## How a frame reaches the viewer

1. [MicaPlex.ps1](../MicaPlex.ps1) resolves the subject, view count, sensor geometry and timing options. [weather_studio.py](../weather_studio.py) starts the control adapter and an offscreen Unreal game. The `-Realistic` profile adds [renderer and atmospheric settings](../studio_profile.py).
2. The [site loader](../Sim/Source/KDABOptics/ScenicSite.cpp) selects the local tileset from [KDABTiles](../Sim/Content/KDABTiles). [HybridCity.cpp](../Sim/Source/KDABOptics/HybridCity.cpp) shares the georeference, applies the local polygon and streams the surrounding city. Wait for the city and initial camera state to settle before measuring.
3. [CircuitReplay.cpp](../Sim/Source/KDABOptics/CircuitReplay.cpp) advances the synthetic traffic. [Articulation.cpp](../Sim/Source/KDABOptics/Articulation.cpp) handles moving aircraft parts. Runway assignments and timing are illustrative. Live pose inputs may override the replay.
4. The [runtime](../Sim/Source/KDABOptics) renders the camera views. [OpticsImaging](../Sim/Source/OpticsImaging) and [GPU shaders](../Sim/Shaders) project the image and publish the sensor layout. Additional independent optical centers increase capture cost.
5. [stream.py](../stream.py) reads the latest frame and associated metadata from Windows shared memory. Slow readers can miss publications. Check the serial, timestamp and camera records before comparing two frames.

## Send live commands

Start the visual viewer first. It already serves HTTP on **127.0.0.1 port 49009**. Do not run a second bridge. Use an additional PowerShell terminal on the same machine.

```powershell
$root = 'http://127.0.0.1:49009/v1'
Invoke-RestMethod "$root/fleet"
Invoke-RestMethod "$root/rig"
$sky = @{ preset='rain'; day='2026-06-21'; hour=19.25; rain=0.5; east_mps=4; north_mps=-1 }
Invoke-RestMethod "$root/environment" -Method Post -ContentType 'application/json' -Body ($sky | ConvertTo-Json)
Invoke-RestMethod "$root/observed"
```

Times of day are UTC decimal hours. A 202 response means the bridge accepted the input. Inspect `/v1/observed` for the applied configuration and wait for settling. `/v1/state` reports the last accepted commands. Keep these unauthenticated services on loopback.

For high-rate control send one UTF-8 JSON object per UDP datagram to **127.0.0.1 port 49008**. For example, this sets an airborne Cessna pose.

```json
{"kind":"truth","id":"C172P","t":1.0,"lon":-81.0451,"lat":29.1808,"h":50,"heading":65,"pitch":6,"roll":0}
```

The equivalent HTTP endpoint is `POST /v1/truth/C172P` with the same fields except `kind` and `id`. Use increasing timestamps in seconds, one writer per target and a common clock for coordinated motion. The receiver buffers poses for interpolation and holds on data loss. A one-off command does not describe a trajectory. See [pose_client.py](../pose_client.py) for synchronized submission and [bridge.py](../bridge.py) for exact schemas and limits. The visual studio disables measurement and recognition POST routes.

| Quantity | Convention |
| --- | --- |
| `lon`, `lat`, `h` | WGS84 decimal degrees and ellipsoid height in metres. Locally the modeled ellipsoid height is approximately MSL height minus 28.369 m. |
| Aircraft pose | Plan center at bottom of mesh bounds. Heading clockwise from true north, pitch positive up, roll positive right wing down. Angles in degrees. External poses use supplied height directly. |
| Camera | Heading relative to rig, translation in forward/right/up metres. Local geospatial math uses east/north/up metres. Unreal coordinates use east/south/up centimetres. |
| Rig | [Base definition](../Data/rig.json) has a historical 1.5 m mast. The rooftop launcher overrides it to 6 m. Always use realized per-frame poses for comparisons. |
| Image | Integer pixel centers. Camera-local origin is the upper left of the active sensor. Add `video_x` and `video_y` to locate the sample within a recording. Exclude the attribution footer from measurements. |

## Match a frame to its exposure

Choose a run and sensor from [camera_records.json](metrics/camera_records.json). Locate its original Live.mp4, film.json and timestamps.csv in the extracted gallery. Use the zero-based playback frame index in `film.serials`, then find the same serial in the timing table. Repeated serials are held exposures. Scene time follows synthetic replay and may differ from wall time. The edited chapters have separate mappings in [the timing tables](metrics).

## Optional MCP adapter

Run [optics_mcp.py](../optics_mcp.py) as a local stdio server using the virtual environment's Python executable. The adapter sends requests to the running studio. Use `site_config` for static definitions, `observed_scene` for realized values and `set_format` to control an individual camera. The following arguments select a square stereographic sensor. Replace the illustrative timestamp with one newer than the last update for this camera.

```json
{"id":"cam2","t":4,"projection":3,"fit":1,"aspect":1,"fov":180}
```

Projection IDs 0 through 3 select equidistant, rectilinear, equisolid and stereographic. Fit IDs 0 through 2 select circle, width and diagonal. Rectilinear views require width or diagonal fitting and at most 155°. For direct HTTP, send the same fields except `id` to `POST /v1/format/cam2`. Preserve the type of the integer fields. Use a single writer per sensor to avoid conflicting viewer and external changes.

## Repeat a recorded configuration

The original overnight schedule has ended. [reproduce.py](../reproduce.py) reads the [saved arguments](metrics/capture_presets.json) of the 13 recordings in the camera table. The first two commands only inspect settings. The third records a new take using your configured ion account. Close the viewer and other simulators first.

```powershell
python reproduce.py
python reproduce.py R5_array5
python reproduce.py M6_roof_B739 --record my_departure_01
```

Choose a unique tag for each new recording. The example writes under `Results/Overnight/my_departure_01`. Each archived configuration has a 900-second runtime budget including warmup. Scene readiness, available storage, streaming data and hardware affect results. Reproducing parameters cannot guarantee identical pixels or throughput. The scheduled entry point retains the original deadline.
