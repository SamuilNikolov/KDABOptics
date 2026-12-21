# KDAB Optics research reference

> Historical experiments use several different rigs and optional analysis modules. For the current visual-only viewer and downloadable results see the [project overview](README.md). Paths under Results describe local outputs. The release includes the overnight gallery. Older experiments may require regeneration, local inputs or different engine builds.

**[MicaPlex departures and Google 3D terrain](HYBRID.md)** · Aircraft views (<code>Results/Hybrid/Focused/Departures.png</code>)

**[Weather studio and live controls](WEATHER.md)** · Run `python weather_studio.py view --panel --seconds 600` for the visual simulator without recognition.

**[Start here for the replay, sensor controls and research results](START_HERE.md)**

Open **Sim/KDABOptics.uproject** using the installed Unreal Engine 5.6 and Cesium for Unreal 2.18. The map is /Game/Maps/Observatory. The source projects are untouched. The Unreal 5.8 toolchain failed in engine headers on this machine. The 5.6 build uses the installed MSVC 14.38 and combined meshes prepared for this version. No ion token, paid imagery, online basemap, or remote computer is required.

## Fast start

For the MicaPlex flyby with local simulated reports and 42 parked models, open PowerShell in this folder and run

```powershell
python preflight.py
python lab.py --rooftop --demo --monitor
```

After the scene loads, the monitor opens for the two-minute run. Press 1–6 for a single camera, 0 for all six and F for the next lens preset. Esc closes the display. The simulation continues until its timer expires. For a console-only run replace `--monitor` with `--save-monitor`. To bring your own simulated reports omit `--demo`. Add `--seconds 600` for ten minutes of replay. Use only one instance at a time.

The rooftop shortcut sets the 12 cm virtual mount with six 135° lenses pitched up 25°, 1024 px cached cubes and sensors, 2×2 ray sampling, the enhanced airport and the alt 737 paint. It starts near the 737 climb at 470 seconds. For example, append `--fisheye-fov 190 --fisheye-pitch 12` to start wide. Live changes replace all six intrinsics and relative poses. The saved map, camera defaults and baseline project data remain unchanged.

Live rig demonstration (<code>Results/Monitor/Control.mp4</code>) shows changes from 135° to 160° to 190° and back. The lab delivered 347 observed images over 29 seconds, averaging 11.96 Hz with a 76 ms median from capture to analysis. The recording sampled 337 distinct frames, holding the prior image for 11 presentation slots to preserve playback time. It is a display recording with labels and compression. Use unannotated raw samples for analysis.

## Run the real-time testbed
From this folder in PowerShell, with no other instance of the simulator or bridge running, use

```powershell
python lab.py --demo --seconds 120
```

This launches a bounded, offscreen Unreal game, the local control bridge and a six-camera image tracker. Traffic starts at scene time 8.25 s, runs at 1× and reaches the A320neo pass a few seconds after startup. The demo supplies nominal synthetic reports on the measurement channel from the same schedule, with 0.85 s of lookahead. It rejects additional report writers. Omit `--demo` to start in visual-only mode and supply independent reports. The game ends after the selected duration or when the launcher exits. The latest run replaces Results/Streams/lab.json, lab.log and LabPreview.png. No video archive is written.

Once the console says the local lab is running, open [the six raw views](http://127.0.0.1:49009/v1/vision/atlas.png) or [camera 0](http://127.0.0.1:49009/v1/vision/cam0.png) for a snapshot. Refresh for a new frame. Use these loopback endpoints for automated work.

| Endpoint | Content |
|---|---|
| GET /v1/vision | Latest image detections, locked tracks, residuals, analysis phase, clock, producer counts and latency. Check status and age before using results. |
| GET /v1/vision/alerts | Last 128 event onsets across epochs, including frame and event type. |
| GET /v1/vision/cam0.png through cam5.png or atlas.png | One fresh unannotated PNG with X-Optics-Frame and X-Optics-Time headers. Only one encode at a time. HTTP 429 when busy, 503 if disabled or stale. |
| POST /v1/vision/reacquire | Send `{"epoch":1}` with the actual current epoch from latest. Discards all locks and starts a new trusted association period. Leaves poses, reports, replay time and past events intact. |

For continuous pixels use `stream.Subscriber(pid)` on this Windows x64 machine. Read `frame = subscriber.read(timeout=1)` in a context manager. Each returned frame owns a BGR array, six realized camera calibrations in `meta['cameras']`, playhead, capture timestamp and skip counters. The publisher keeps only two frames. Slow consumers skip frames without blocking gameplay. For an existing game, enable EnableFrameStream on KD_LiveFeed or add `-OpticsStream -OpticsStreamHz=12 -ReplayRate=1`, find the stream PID in the log and run `python bridge.py --stream-pid PID` instead of the lab launcher. Keep diagnostic `-OpticsStreamTruth` off. Vision rejects truth-bearing metadata.

The launcher defaults to `--edge 1024 --cube 1024 --hz 12 --clock scene`. Try `--layered --hz 24` for faster previews with reduced shadow fidelity. The rate is a target, subject to GPU load. Six 1024 px sensors at 12 Hz delivered 11.94 Hz with a 191 ms 95th percentile delay through image tracking in a five-second full-scene test. Monitor results add comparison time. See the measured example (<code>Results/LiveReport.png</code>) and Results/Streams for complete runs.

**Align timestamps before interpreting discrepancies.** In scene mode, submit each report with `t` on the replay clock, using the same bridge for every seek. A seek empties per-aircraft queues. The monitor pauses when replay pauses. For a synchronized externally driven fleet, use `--clock poses` with the common sender timestamp. For independent single commands use `--clock capture` with local Windows Python `time.perf_counter()` seconds and compensate for pose buffering. Use increasing timestamps per aircraft. The bridge looks up exact or bracketing samples at frame analysis time in a 512-sample queue per ID. It interpolates gaps up to 250 ms and never extrapolates or waits for delayed input. Insufficient timing coverage appears as a missing report.

The tracker requires stationary lenses. It resets after changed optics, rig pose, weather, a seek, backwards time or gaps over 350 ms. After seven warmup frames it finds proposals from pixels before querying reports. On first aligned reports, eight frames form a trusted association interval. Locks never follow subsequent report jumps. Only request fresh association during another trusted interval. A sustained disagreement needs at least two locked views and three consecutive median errors over 1.5° with gaps at most 160 ms. A sustained missing report with visual support is recorded separately. Co-located views share a panorama and cannot independently establish range. Image scores are uncalibrated. A lost lock, insufficient evidence or absence of an alert cannot establish integrity.

Run `python check_bridge.py` and `python check_stream.py` without Unreal. For GPU validation, close the lab and run these commands sequentially. Each test replaces the results for its own configuration. The final two game tests compare nominal, displaced and missing reports against live pixels on separate synthetic passes.

```powershell
python verify_stream.py
python verify_stream.py --edge 1024 --hz 12
python verify_stream.py --layered --hz 30
python verify_stream.py --layered --edge 1024 --hz 24
python verify_vision.py
python verify_vision.py --layered --hz 24
python stream_report.py
```

For a separate trial, add `--tag trial2` to either verification script. This preserves the untagged runs read by stream_report.py.

### Live display

With the lab running, open another terminal in this folder and run `python scope.py`. The desktop viewer requests the raw six-camera image and its analysis together. It always displays the newest available observation. The inbound stream can skip frames on a busy computer. A display marked HOLD or STALE is historical. Space freezes just the display, 0 returns to the grid, 1–6 select cam0–cam5, M toggles measurement outlines, Tab cycles the magnified details and Esc closes the viewer. The two enlarged crops use nearest-neighbor samples from the original eyes. The labels come from report association. They are not aircraft-type classifications.

For shared ring control use `python scope.py --control --radius 0.12`. Press F to advance through fields at +25°, then two wide-angle presets at +12°. This resets relative camera geometry, projection to equidistant and EV to 14. Do not use this option while another source owns camera poses. A change clears existing optical locks and the tracker warms up again.

For a saved still without a window, run `python scope.py --save` while the lab is running. With no running lab, use `python scope.py --archive Cube1536`. See the six-eye display (<code>Results/Monitor/Cube1536Atlas.png</code>) and enlarged cam0 (<code>Results/Monitor/Cube1536Cam0.png</code>). The image crops and outlines are confined to the display. The detector and raw image service never receive them.

### Optional runway layout

Use `python lab.py --demo --runway-pair --seconds 120 --edge 1024 --cube 1536 --grid 2 --hz 12 --start 952.8` to try a second optical layout. It is temporary. The saved scene and standard launch retain the six 190° lenses. The preset sets up the six sensors over the same local control channel, at the same mast position. Its headings stay fixed in the rig frame.

| Channel | Initial true heading | Pitch | Circular field |
|---|---:|---:|---:|
| cam0 | 240° | +0.5° | 46° |
| cam1 | 315° | +12° | 190° |
| cam2 | 45° | +12° | 190° |
| cam3 | 135° | +12° | 190° |
| cam4 | 225° | +12° | 190° |
| cam5 | 245° | +2° | 46° |

When you add `--direct`, any live lens set to 80° or less uses its own HDR render at the cube face resolution. It has a one-degree guard band and resamples through the same calibrated circular projection. The command line equivalent is `-OpticsDetail`. Each such lens adds a scene capture. With this option off the same lens parameters crop the shared cubemap. The per-camera `direct` flag in the observed state confirms which path is active. Changing the field of view at runtime selects the rendering path automatically. These virtual cameras have no physical stereo baseline, so an angle agreement across lenses does not independently measure distance.

### Testing longer image histories

The live classifier normally takes consecutive images. Both lab.py and bridge.py accept `--history-stride 1` (default), 2 or 3. The longer options interleave independent histories so that every delivered frame still gets a score after warm-up. At stride 3 this takes 21 frames and three times the history storage. For a short example run

```
python lab.py --demo --seconds 12 --runway-pair --direct --history-stride 3 --edge 1024 --cube 1536 --grid 2 --hz 12 --start 952.8
```

The paired comparison in Results/Cadence/Pairing.png used the same images for both histories. The default gave 90 supported two-view measurements in 450 monitoring frames, compared with 87 at stride 3. Neither setting obtained a supported approach measurement. The set consists of short, correlated synthetic clips, so it cannot establish real-world detection probabilities. See cadence_run.py for acquisition and cadence_score.py for the separate evaluation.

## Alternate local airport

Use `--scenic` with lab.py to switch from the original Cesium 3D Tiles 1.1 scene to a sibling local set with a more detailed terminal, control tower annex, speedway seating, canopy and training ramp. Use `--scenic --no-parked` to study the same geometry without parked 3D models. The underlying aerial imagery can still contain ground markings, aircraft and shadows. The saved map and original tiles stay intact. The equivalent Unreal startup flags are `-OpticsScenic` and `-OpticsNoParking`. The feed's Enhanced Scenery and Parked Aircraft properties are read at startup.

The geometry survey (<code>Results/Scenery/Survey.png</code>) uses the cached elevation points. Seating, facade finishes, taxi lines, roof equipment and parked aircraft are synthetic. The 40 trainers and two terminal jets are static foreground and background clutter. They cannot be moved through the five-aircraft API and supply no truth to the detector. Add `--airline` for the alternate B739 finish.

To rebuild from the existing field tiles and local data, run these steps from this folder in order.

```powershell
python scenery_scan.py
python ramp_scan.py
python scenic_tiles.py
python scenic_tiles.py --publish
.\ue.ps1 sitecapture
python develop.py 14 site
python scenery_review.py
```

The publish step copies six checked GLBs and two manifests on this computer only. The extra set reuses 38 original files. Geometry checks (<code>Results/Scenery/Validation.json</code>) compare all 31,407 ground triangles in the modified sector and screen the additional geometry against sampled flight envelopes. Parking checks (<code>Results/Scenery/parking.json</code>) include contact, convex plan separation and 3D hull intersections against selected neighboring structures. The smallest plan gap between aircraft was 0.94 m. These checks cover the scripted routes. Arbitrary API commands can still cause clipping.

Compare the same camera positions (<code>Results/Scenery/Change.png</code>), airside detail (<code>Results/Scenery/Airside.png</code>) and 25 inspection views (<code>Results/Scenery/Proof.png</code>). The automated inspection confirmed 100% tile load, 44 tile mesh components and all 42 parked models at their specified transforms. Distant trees and low-resolution surfaces outside the detailed patches remain simplified.

## Live controls
**Press Play for automatic traffic.** After the local tiles load, all five aircraft enter repeating circuits at 3× speed. No sender is needed. Use the KD_LiveFeed actor's Rate to slow down, or disable AutoReplay to start with the saved static poses. For CLI use `-ReplayRate=1 -ReplayStart=8.25` for real time, or `-StaticOptics` to start at the saved inspection poses. 07R carries three staggered 600 s light aircraft circuits, 07L two 960 s jet circuits. These are continuous synthetic racetracks and taxi returns for scene testing. They do not model airline procedures or air traffic control. The lower-resolution outer terrain now spans the complete circuits.

Press Play to see the six live fisheyes, arranged in row order from cam0 to cam5. The number keys 1–6 select a single lens, and 0 returns to the grid. KD_LiveFeed controls the two resolutions. CubeSize is the source cube face width. Edge is the delivered square sensor width. Both default to 768 pixels. For standalone runs the switches are `-OpticsCube=768 -OpticsEdge=768 -OpticsView=0`. The GPU renders co-located lenses from one HDR cube per frame. Each distinct optical centre costs one additional six-face scene capture. This can materially reduce throughput.

Press Play to bind the loopback receiver. Run `python bridge.py` from this folder to use the HTTP adapter. JSON POST paths at `http://127.0.0.1:49009` are below. Use application/json and monotonically increasing seconds per stream. GET /v1/state returns the last accepted input for each stream, not a render acknowledgement. GET /v1/fleet and /v1/rig return the static definitions. The bridge retains a bounded in-memory history. For higher rates send UTF-8 JSON directly to 127.0.0.1 UDP 49008, including kind and id. Use one writer per target.

| POST path | Sample JSON body |
|---|---|
| /v1/truth/C172P | {"t":1,"lon":-81.0451,"lat":29.1808,"h":50,"heading":65,"pitch":6,"roll":0} |
| /v1/animation/DA42 | {"t":1,"gear":0.5,"rpm":2100} |
| /v1/report/C172P | {"t":1,"lon":-81.0448,"lat":29.1808,"h":50} |
| /v1/rig/rig | {"t":1,"lon":-81.04348,"lat":29.18364,"h":-4.489,"heading":258.128,"pitch":0,"roll":0} |
| /v1/camera/cam0 | {"t":1,"forward":0,"right":0,"up":0,"heading":0,"pitch":12,"roll":0} |
| /v1/lens/cam0 | {"t":1,"fov":190,"ev":14} |
| /v1/noise/cam0 | {"t":1,"electrons":8000,"read_e":3,"seed":221} |
| /v1/replay/fleet | {"t":1,"seconds":8.25,"rate":1} |
| /v1/weather/site | {"t":1,"sun_azimuth":43,"sun_elevation":39,"sun_lux":65000,"fog_density":0.007,"sky_factor":1.25} |

Weather applies to the whole scene. Use the MCP tool `set_weather` with id `site` or use the same fields over HTTP or UDP. Set solar azimuth clockwise from true north (0–360°), elevation above the horizon (1–89°), directional light intensity (100–120000 lux), Unreal exponential fog density (0–0.2) and skylight multiplier (0–3). Send all fields together. These are synthetic daylight settings. Fog density has no calibrated conversion to visibility distance. Haze luminance scales with the direct light. The rig keeps its original exposure until changed through the lens endpoint. GET /v1/observed returns the lighting components' realized settings in `weather`. A stamp of -1 means the level defaults. Wait for `settled` after a change. The live renderer allows 24 frames for the atmosphere to update and refreshes the cached background during this interval. Rapid changes will reduce preview performance.

Use GET /v1/observed or the MCP tool observed_scene for the realized Unreal state. It includes camera extrinsics, intrinsics, poses, per-aircraft source, input counts, frame number and circuit time. A query samples the game after applying pose updates. It does not wait for display presentation or read back image pixels. With the game stopped, this endpoint returns HTTP 503. Poll from one client at a time. The loopback socket answers at most one state request per game tick. Run `python verify_controls.py` for a bounded game test on an isolated HTTP port. It exercises pause, live overrides, a displaced lens, a moved rig, report isolation, stale inputs, seek and resume.

Any truth update takes control of that aircraft only. It holds its last position if the source stops sending. A replay command returns all aircraft to the scripted trajectories, seeks to the specified scene time and sets the rate (0 pauses, 1 real time, maximum 16). GET /v1/circuits lists phase events and offsets. For a particular aircraft, subtract its offset from its event time and reduce modulo its period. Scene times 11.04, 28.48, 219, 420.64 and 490.4 s show the closest passes for the A320neo, C172P, DA62, DA42 and B739 respectively.

Lens changes apply immediately. FOV is the full circular angle (30–240 degrees), EV is a fixed photographic exposure setting (0–24). Increasing EV by one halves the incoming linear light. Image formation uses a fourth-order polynomial in squared incidence angle, 17 bisection steps for nonzero distortion, and the same tone curve as develop.py. The optical axes come from each attached actor. Change Data/rig.json and reassemble for persistent extrinsics. Intrinsics load at game start. Square image coordinates scale with Edge using half-pixel boundaries. A live FOV command resets any focal length override. The current lens model is virtual and must be calibrated against hardware before interpreting field accuracy.

C172P, DA42, DA62, A320neo and B739 are the mesh IDs. lon, lat are degrees and h is WGS84 ellipsoidal meters, including the local geoid offset of -28.369 m when converting estimated MSL. Aircraft anchors are at the bottom of the mesh bounding box, centered in plan. Global heading increases clockwise from true north. Camera heading is relative clockwise yaw from rig forward. Pitch is positive up, roll positive right wing down. Angles in degrees. Unreal transforms use east/south/up cm. Interpolation defaults to 120 ms buffering, holds on data loss, resets after 2 seconds. /report is retained on the measurement side only. The testbed never transmits aviation messages.

### Read a synchronized frame

Use `python frame_client.py cam0 --count 60` from another local terminal while the lab is running. Choose `atlas` for all six images in a 3×2 grid. The client reads the latest available sample with increasing serial numbers and reports end-to-end frame age. Slow clients can skip samples. Use PNG endpoints for individual stills and the raw path when you need the observation and calibration for those exact pixels.

```python
from frame_client import Camera
from optics import lens_from_record

with Camera('cam0') as camera:
    packet, bgr = camera.read(wait_ms=500)
    lens = lens_from_record(packet['calibration'], 0)
    tracks = packet['vision']['tracks']
```

- `GET /v1/vision/cam0.raw` through `cam5.raw`, or `atlas.raw`, returns one frame. The prefix is an unsigned 32-bit little-endian JSON byte count. UTF-8 JSON follows, then packed row-major, top-down BGR8 bytes. The first dimension of `shape` is height. Coordinates in `vision.objects` always refer to individual lenses. Even one-lens requests include all six models and the full association result.
- `GET /v1/vision/calibration` and MCP `vision_calibration` read the latest realized image geometry without pixel data. These can advance between calls. To avoid that race use the raw sample. `GET /v1/observed` is the separate game-state query.
- For a newer sample append `?after=120&wait_ms=500`. A 204 response means no newer sample was ready. A 409 response indicates a serial ahead of the producer, including after a session restart. Reopen the client on restart. The wait limit is 1000 ms. There are three concurrent requests, with 429 on saturation and 503 for a missing or stale stream. The transport adds no history queue and holds no image lock during network writes. This path is for trusted local clients.
- Lab summaries include the latest realized optics and a rolling timing breakdown. `publish_ms` is capture to shared-memory publication including render and readback, `receive_ms` includes polling and pixel conversion, and `analysis_ms` covers image processing and association. The interval array is p05/p50/p95. Age and stage arrays are p50/p95. Times use the host monotonic clock. Application throughput is different from simulation time.

### Keep the other cameras monitoring

Use `--isolate-cameras` for a stationary array with one or more adjustable views. A local change to one through four cameras discards their image histories for the warmup period, removes local identities and votes, and leaves other camera locks in place. Affected channels cannot corroborate motion during warmup. See `changed_cameras`, `warming_cameras` and `retired_cameras` in each sample. After lock acquisition the returning cameras may supply detections but cannot acquire new identities by themselves. Explicitly request reacquisition during a new trusted interval to include them again.

Weather, replay, clock discontinuities and edits to five or six lenses still invalidate the entire array. A moving camera cannot use a stationary background detector while it keeps moving. Leave this option off to restart the entire measurement interval after any lens change.

### Synchronized aircraft and camera poses

Send one JSON body to `POST /v1/poses/scene` or call MCP `set_poses`. For direct loopback UDP include two additional outer fields `"kind":"poses","id":"scene"`. The example moves one aircraft and points one lens in the same game tick.

```json
{
  "t": 10.25,
  "items": [
    {"kind":"truth","id":"C172P","lon":-81.0451,"lat":29.1808,"h":50,"heading":65,"pitch":6,"roll":0},
    {"kind":"camera","id":"cam0","forward":0,"right":0,"up":0,"heading":5,"pitch":12,"roll":0}
  ]
}
```

One writer supplies increasing seconds across all batches and overlapping single-target commands. Include 1–12 distinct aircraft, rig or camera poses, with one outer timestamp. Members carry the same fields as individual commands except for t. A malformed or stale member rejects the entire update. The encoded UDP envelope must fit in 4096 bytes. A 202 response confirms local submission. Read `/v1/observed` for Unreal's accepted group count, most recent size and timestamp, and interpolated per-target seconds under `poses.applied_s`. Each batch counts as one accepted command. Delivery over UDP is best effort. Keep reports, animation, optics, weather and replay commands separate.

Use a consistent set of members at a steady real-time cadence. The first pose applies immediately. Subsequent samples share a buffered sender clock and interpolate position and orientation. Missing data holds the last pose. A two-second gap or switch between grouped and individual control restarts interpolation. Timestamps still have to increase. A fleet seek returns aircraft to circuit control and leaves camera poses intact. Changing camera pose clears vision history. Keep the cameras fixed during detection trials.

### Match external reports to buffered poses

For external control of all five aircraft, start a fresh local lab with `python lab.py --seconds 120 --clock poses --edge 1024 --cube 1536 --grid 2`. In another shell run `python pose_client.py` after the first frame. The client sends a nominal local pass with 30 Hz pose groups, 10 Hz separate reports and 6 Hz animation commands. It returns the aircraft to their circuits at the end. Use this mode without `--demo`. Use the default scene clock to monitor the built-in circuits.

Use the same increasing sender time in seconds for the pose and report channels. The pose clock uses the instant Unreal rendered after interpolation. Only a shared timestamp enters the image stream. The monitor waits in `awaiting_poses` if any aircraft lacks a synchronized pose. A held sample pauses measurement. Seeks, loss of synchronization and long interruptions clear accumulated evidence. Do not compensate again for the 120 ms buffer. The independent `--clock capture` option instead expects local capture time and requires the client to account for buffering.

For separate bounded tests use `python verify_sync.py` for input timing and `python verify_pose_clock.py` for the complete synthetic comparison. Run these one at a time with other lab sessions closed. `python sync_review.py` summarizes both in the timing and comparison sheet (<code>Results/Sync/Review.png</code>).

## Airframe motion and contact

Play uses a split exterior on each of the five aircraft. The root retains the original pose reference. The C172P has fixed wheels. Both Diamonds and both jets retract two seconds after liftoff and deploy by final, with smooth five-second transitions on the Diamonds and eight-second transitions on the jets. Propeller and fan phase follows a repeatable integrated speed curve. Pausing or seeking a circuit also pauses or seeks the automatic shaft angle.

Use `set_animation` via MCP, the HTTP example above or UDP kind `animation` with the aircraft id. Both numbers are required. Set instantaneous gear extension in [0,1] with 1 fully down and shaft speed in [0,10000] RPM. C172P requires 1. This control is independent of pose and reports. Manual RPM uses wall time even when replay is paused. Send RPM 0 for a frozen pose. A truth override alone holds the last extension and phase. A fleet seek restores automatic motion for every aircraft. Observe `gear`, `rpm`, `shaft_deg`, `moving_sections` and `animation_source` in /v1/observed. The normal camera stream omits these truth fields.

The saved edit-time actors retain their one-piece meshes. The game creates transient moving components on startup. Use `-FixedAirframes` for a static exterior comparison. Missing split assets trigger a warning and a per-model fallback. The local file setup is for editor and standalone game runs. Packaged builds would also need the dynamic assets and data files staged.

The hinge locations, fan speeds, fold paths and gear timing are approximations for synthetic silhouettes. Fully retracted gear is hidden. Doors, wheel spin, strut compression, independent throttle, and control surfaces are unmodelled. Live preview has instantaneous shutters. Offline captures can integrate motion. Phase aliasing is visible at low sampling rates. Manual commands can deliberately produce impossible configurations.

Inspect ground and flight views (<code>Results/StanceGA.png</code>), jet views (<code>Results/StanceJets.png</code>) and actual rooftop sensor crops (<code>Results/Studies/articulated/Passes.png</code>). The crops use projected labels and a separate empty background to choose views. These are visibility checks. The image-only detector never receives those inputs.

### Aircraft finishes

The fleet sheet (<code>Results/Fleet.png</code>) and same-view surface comparison (<code>Results/Finish/Comparison.png</code>) show the five aircraft after material changes. During the parts import, `Scripts/optical_finishes.py` creates 37 opaque, two-sided materials under `/Game/OpticalFinishes`. They retain the existing livery textures. Roughness, specular response and metal fraction vary by surface. Cockpit glazing uses a view-dependent opaque tint, without modeled cabin illumination or transmission. Physical reflectance measurements were unavailable. These materials are used on the 26 moving parts in game mode and in the inspection captures. The original static model assets stay available. The saved editor preview without the moving sections can look different.

Use `python finish_review.py` after developing the inspection captures to check material bindings against the actual mesh packages. The comparison depends on the archived original inspection renders. The initial coverage study predates this material revision.

The training fleet side views (<code>Results/Livery/Broadsides.png</code>) show synthetic Embry-Riddle-inspired markings for C172P, DA42 and DA62. They use original wing motifs, illustrative paint and fictional lab IDs. No official livery, affiliation, specific airframe or current operation is implied. Separate left and right texture regions keep the lettering readable. The DA42 uses a corrected texture orientation on its original skin. The forward inspection views (<code>Results/Livery/Forward.png</code>) include illustrative DA62 cowling details painted on the surface. Its vents have no internal geometry. The Airbus and 737 retain their imported markings.

To rebuild these surfaces, run `python academy_paint.py`, then `.\ue.ps1 parts`. The three generated atlases and their hashes are in SourceAssets/Academy. After capture and development, run `python livery_review.py` for both contact sheets and the material checks. Earlier image studies represent the appearances at capture time. Reacquire imagery and retest the detector before comparing performance across revisions.

### Alternate 737 exterior

Both jets from each side (<code>Results/JetReview/Jets.png</code>) show the optional Delta-inspired 737-900ER and the imported A320neo demonstrator. Use `--airline` in lab.py, `-OpticsAirline` on a game launch, or enable Airline Paint on KD_LiveFeed before pressing Play. The LAB 05 markings are fictional. They do not represent a verified flight or an affiliation. The variant restores the original ten cabin window faces, closes six open windshield panes, and separates nacelle, intake, exhaust and fin materials. The tinted glass is opaque. The gear, fan animation and original exterior bounds are unchanged. Omit this switch to reproduce the earlier studies.

Rebuild with `python jet_skin.py`, `python jet_body.py`, `.\ue.ps1 jet`, `.\ue.ps1 jetcapture`, `python develop.py 14 jet` and `python jet_review.py` in order, after the moving sections. The import checks the mesh and texture hashes and all material slots. SourceAssets/Airline/body.json lists the added faces. The 18 s motion check in Results/JetReview/lab.json used the 135° ring at +25° with paired motion, layered scenery, pacing and low latency from scene time 458 s. Its live tracker supplied B739 angles in 199 of 201 monitoring frames. These are associations in one brief takeoff sequence, without independent correctness scoring.

## Pixel integration and close-range detail

For the full scene with the detailed parking area, six 1024 px sensors and four samples per pixel, run

```powershell
python lab.py --seconds 120 --demo --cube 1536 --edge 1024 --grid 2 --hz 12
```

The editor property PixelGrid, native `-OpticsGrid=N` and Python `--grid N` take values from 1 to 4. The shader traces N × N rays distributed across each square pixel into the same HDR cube. It averages linear light before exposure and tone mapping. A ray outside the circular gate contributes zero. The model represents a uniform square photosite. It has no measured optical point spread function. Optional noise and exposure are described below. Frame metadata records grid, cube and edge. Grid 1 retains the original centre sampling for comparison.

The short pixel response test (<code>Results/PixelResponse.png</code>) found a trade-off. Four samples reduced edge error against a 16-sample estimate, but the existing detector matched fewer supported targets. The comparison shares the same 1536 px source cube. It cannot validate the cube against real optics. Use the following commands to repeat the test. The last two runs export double resolution for a separate CPU integration check. All four use a common starting instant.

```powershell
python sequence.py --study pixel_point --start 10.29 --frames 16 --fps 12 --edge 1024 --cube 1536 --grid 1
python sequence.py --study pixel_quad --start 10.29 --frames 16 --fps 12 --edge 1024 --cube 1536 --grid 2
python sequence.py --study pixel_reference --start 10.29 --frames 4 --fps 12 --edge 2048 --cube 1536 --grid 2
python sequence.py --study pixel_sub --start 10.29 --frames 4 --fps 12 --edge 2048 --cube 1536 --grid 1
python pixel_response.py
python sampling_audit.py
python verify_stream.py --edge 1024 --cube 1536 --grid 2 --hz 12 --tag campus
python verify_vision.py --edge 1024 --cube 1536 --grid 2 --hz 12 --tag campus
```

Campus comparison (<code>Results/CampusReview.png</code>) uses real captures from this project. The road and parking footprint estimates use intensity measurements from the locally cached 2018 USGS Volusia lidar. Results/scan.json lists contributing LAZ files. Results/Intensity.png shows measured reflectance and Results/CampusNear.png shows the derived ground texture. The 25 cm intensity grid and 12.5 cm texture spacing describe raster sampling, not survey accuracy. Raw elevations stay on the original terrain facets. Painted markings, material finishes, vehicles, lamps, plantings and entrance detail are approximate. The scene does not portray current occupancy. Use `python campus_scan.py` to refresh the intensity cache, then `python tiles.py --terrain-only` and `python tiles.py --park-only` for local artwork changes.

### Motion exposure and sensor response

Actual crops from two passes (<code>Results/Studies/shutter/Shutter.png</code>) show the same scene time at different exposure settings. Reproduce the fixed numerical test with `python exposure_study.py --record` then `python check_exposure.py`. The second command works from the saved frames alone. Run `python test_exposure.py` for guardrails. The twelve named study slots are in use. The shutter test owns the name `shutter`. Avoid replacing old datasets during unrelated experiments.

For a named capture, `sequence.py` accepts `--shutter-ms 16 --samples 5 --electrons 8000 --read-e 3 --seed 100`. The Python function `sequence.record` also accepts an exposures list with one `sequence.exposure(...)` per frame. The global shutter uses 3 to 15 odd, uniformly spaced midpoint samples over 0–100 ms. The default is a single instant. Every temporal sample renders fresh scene geometry including articulated parts. The shader averages linear light in half precision before tone mapping. All timestamps, positions and poses in the JSON refer to the middle sample. Durations vary motion at a fixed EV. They do not rescale brightness. Repeated rendering costs time and is reserved for offline jobs, up to 640 subframes and 1.5 billion total subframe pixels. The plate stays clean.

Noise runs on the GPU for both live and offline images. Each eye has an independent live setting. Use 64–1,000,000 electrons per unit of linear signal and 0–100 electrons RMS read noise. Set both to zero to disable. The seed is an integer from 0 through 2,147,483,647. Live draws advance every game frame. Offline jobs use the exact key for each scheduled frame. Shot variance is proportional to signal and read variance is constant. Both are approximated as independent Gaussian terms per channel. This model omits photon counting at very low flux, hardware saturation, color filters and compression artifacts. Values are synthetic and have no measured correspondence to a physical camera.

The live tracker measures change density directly from pixels. A crowded motion mask triggers 3×3 spatial averaging on that lens only. Excessive residual changes or more than 96 regions on one lens withhold its proposals for that frame. Inspect `filtered_lenses` and `withheld_lenses` in the vision result. Do not interpret missing evidence as proof of consistency. New random draws preserve existing tracks. Sensor setting changes require fresh trusted acquisition.

```powershell
python verify_noise.py
python verify_noise.py --track --tag adaptive
python verify_vision.py --cube 1536 --grid 2 --electrons 1150 --tag lowlight
```

### Airfield and nearby buildings

Field views (<code>Results/FieldReview.png</code>), matched viewpoints (<code>Results/FieldComparison.png</code>) and ground fixtures (<code>Results/FieldProps.png</code>) show the local Unreal scene. The 1 m reflectance grid has ground samples in about 15% of cells across the 4.096 × 3.072 km central area. Coverage varies widely. USGS color imagery, interpolation, procedural surfaces and hand-drawn paint supply the rest. A bright stripe check agrees within 25 cm in five of six intervals. One peaks 10 m off axis. These results measure internal alignment only. The roof planes use measured local points. Openings, exterior finishes, distance markers, daytime lights and stationary windsocks are illustrative. Do not use this scene for navigation.

Rebuild fixtures after changing paths or terrain. `check_field.py` screens the saved circuits at 50 Hz against fixture footprints. It does not check arbitrary live positions. Review `Results/field_check.json` for fit residuals and clearance estimates. The before and after image needs the archived `*_preField.png` captures.

### Airfield silhouettes and apron detail

Tower and surroundings (<code>Results/Landmarks/TowerReview.png</code>) and terminal and rooftop sightline (<code>Results/Landmarks/ApronReview.png</code>) show the same inspection cameras before and after reconstruction. Canopy detail (<code>Results/Canopy/Review.png</code>) compares the foreground masks. The 6° rooftop inspection lens helps check distant features. The six live fisheyes retain their configured fields of view.

The local laser returns constrain the south tower centre, shaft, gallery, roof and top, four nearby vertical structures, the terminal ridge and eight groups of apron lights. Seventy-two implausible tree proxies were removed from reviewed areas. Sparse returns cannot resolve the exact appearance of the façades, glazing, lattice structures, jet bridges or vehicles. Those details, the service roads and gate markings are illustrative. The 10 cm texture spacing describes the synthetic finish. All terrain patches reuse the original terrain triangles.

Use `python landmark_scan.py` to inspect the local height samples. A full tile rebuild includes all these changes. For a selective update, use `python tiles.py --region-only` for district vegetation and structures, `--canopy-only` for nearby trees, `--landmarks-only` for the additional meshes, or `--field-only` for apron textures after the base terrain is built. Run `python audit_tiles.py`, `python audit_surfaces.py` and `python check_landmarks.py`. After a new inspection capture and development, `python landmark_review.py` and `python canopy_review.py` rebuild the comparisons from preserved original views.

## Watching the simulated aircraft

The flight review (<code>Results/FlightReview/KDAB.mp4</code>) is 46 seconds at 1920 × 1080, 24 fps. Enable English subtitles for the camera and flight phase. The still sheet (<code>Results/FlightReview/FilmSheet.png</code>) shows one view from each shot. The decoded samples (<code>Results/FlightReview/Decoded.png</code>) check the actual H.264 file. All 1,104 frames decoded, and all input frame checksums were distinct. A 1/480 s virtual shutter integrates 2 or 8 Unreal renders per frame, totaling 4,224 samples. No postproduction image animation was used.

The ramp, departure, retraction, bank, rotation and touchdown shots are external inspection cameras. The mast views at 32 and 36 seconds use a 28° fixed and a 13° tracking perspective lens at the virtual MicaPlex position. These views are independent of the fisheye tracker. The live demonstration (<code>Results/Monitor/Control.mp4</code>) is the one to use for reviewing actual optical measurements. The flight review uses the detailed local Cesium tiles, the same trajectory and articulation functions and the alternate jet finish. Distant vegetation is synthetic. The transition to coarse terrain can be visible outside the detailed airport area.

Run `python review_session.py` for 30 proof frames or `python review_session.py --film` to render and encode the entire sequence. The latter requires FFmpeg on PATH. The isolated Unreal process uses a 35-minute test timeout only for this inspection job. Transfer uses two reusable half-float buffers in the local Windows session. The 2560 × 1440 producer waits before reusing a busy buffer. The finished file replaces the previous flight export. Run `python check_movies.py FlightReview` with ffprobe available to decode and compare keyframes. For the second recording run `python verify_scope.py` and then `python check_movies.py Monitor`. These runs serialize access to the lab.

## Rebuild and inspect

The research park comparison (<code>Results/Architecture/Comparison.png</code>) and detail views (<code>Results/Architecture/Detail.png</code>) use identical exposure settings in the Unreal scene. Local 2018 lidar supports twelve raised groups across two park buildings, including two larger rectangular shapes. Their interpretation as mechanical equipment is illustrative. The 19 fitted roof sections keep the original dimensions and planes. Window treatments, cladding, canopies, lighting fixtures, signs and labels are synthetic approximations. Use `python tiles.py --architecture-only` to rebuild the research park structures and forecourt. The architecture check uses the archived initial views, roof measurements and newly developed inspection images.

Run from this folder using PowerShell. Paths to the original project assets are needed only to restore missing inputs with bootstrap.py. Keep Sim/Content/KDABTiles with the project. The saved Cesium file URL is absolute. Run the assembly step if relocating. Build script uses a local Windows junction because the C++ compiler had trouble with Cyrillic path names.

```powershell
python scenario.py
python clean_cessna.py
python refine_airframes.py
python academy_paint.py
python moving.py
python registration.py
python park_audit.py
python campus_scan.py
python field_scan.py
python tiles.py
python audit_surfaces.py
python ground.py
python contact.py
python flight.py
python tiles.py --fixtures-only
python audit_tiles.py
python check_field.py
python check_flight.py
python wheel_audit.py
.\build.ps1
.\ue.ps1 assemble
.\ue.ps1 parts
python check_sections.py
python check_geometry.py
python check_bridge.py
.\ue.ps1 capture
python develop.py 14
python finish_review.py
python livery_review.py
python check_campus.py
python architecture_review.py
python field_review.py
python review.py
python optics.py
python audit_pixels.py
python verify_live.py
python verify_controls.py
python stance.py
.\ue.ps1 stance
python stance.py --review
python sequence.py
python detect.py --frames 48
python score_motion.py
python report_cases.py
python integrity.py
python check_integrity.py
python sensitivity.py
```
Inspect Results/assembly.json, Results/geometry.json and the render logs. Require TILE_LOAD 100.0 and check the component count against the tileset. The 90° camera actors are editable pose previews. Standalone and Play use the native OpticsImaging compute shader. The independent offline check in optics.py uses the common-origin editor cubemap. Six modules are 60° apart and pitched up 12°, with 190° nominal lenses. These are design assumptions. The offline comparison requires zero camera offsets.

For an interactive flyby run `python live_demo.py` during Play. This sends a short deterministic five-plane pass at 30 Hz with no report injection. The bounded verify_live.py starts a separate offscreen game process. Avoid running two instances at the same time.

The verification run saves Reference, Clean (aircraft hidden), Moved and Viewport in Sim/Saved/Optics. Results/GPUReference.png and GPUMoved.png show the raw sensor layout at reduced size. Results/live_*.json records the CPU/GPU comparison and short wall-clock timing during replay, excluding the diagnostic readbacks. Results/Visibility.png pairs each predicted aircraft location with a magnified absolute RGB difference. The count is pixels differing by at least ten levels in any channel within a projected search region. These are truth-assisted visibility diagnostics. Never use them as independent detector outputs. A zero count can reflect sampling, contrast or occlusion.

The Python Ground class interpolates the rendered terrain triangles in local east, north and up metres. Gear.settle fits a rigid three-point stance to that surface using supporting vertices from the source meshes. Results/contact.json tests sampled runway poses and estimates a flat-surface rotation limit at 10 cm tail clearance. The built-in circuits use this solver and a 4 mm interpolation allowance. External truth inputs obey incoming ellipsoidal heights directly.

The contact patch includes low vertices on the inboard tires. The current ground solver and the earlier single-hull version differ slightly. Data/Archive preserves the older independent trajectory and support references for saved clips without moving sections. Run `python archive_pose.py` only to reconstruct those old references. New exports include the current gear and shaft metadata. Use the following commands to reproduce the close-pass visual audit. This profile uses offline export at 2048 pixels across each sensor.

```powershell
python sequence.py --study articulated --passes fine --grid 2
python study_images.py articulated
python review_passes.py
```

## Image sequences and detection
The default `python sequence.py` job renders 48 frames of six 1024² sensors at 12 Hz simulation time. It runs offline and reuses the numbered files in Sim/Saved/Optics/Sequence. The game does not bind a pose socket during sequence capture. Data/sequence.json gives the active frame list. Only read that many files, as older longer jobs may have left additional frames. Frame metadata contains the actual UE aircraft positions, attitudes and sensor axes. PNG files are unannotated 3-by-2 atlases. The fixed replay is sampled at 25 Hz and interpolated with position lerp and attitude SLERP. The offline export deliberately stalls for PNG readback. It is separate from live viewing.

detect.py takes only RGB frames in order. It uses two time differences and velocity-based assignment. A moving camera, exposure change, shadows or unresolved aircraft may confound this baseline. score_motion.py separately compares proposals with the projected mesh hulls, using one-to-one matching within the larger of four pixels and 45% of projected size. Motion.png shows orange geometric truth and turquoise detections. Results count observations per lens per frame. Projection alone does not establish visibility, classification or integrity.

## Optical consistency experiment
Use the default sequence for this regression. The motion detector sees only ordered RGB. `report_cases.py` uses the rendered poses once to synthesize separate WGS84 files in Results/Integrity. It exports realized camera calibration separately. No reports are transmitted. `integrity.py` then reads only the calibration, detections, experiment manifest and report files. Changing the reports cannot move the aircraft or influence the detector.

For the first eight scored frames, `monitor.py` assigns observations to reports one-to-one per lens within 2°. A strict majority locks a track ID. The rest of this short test assumes the same IDs. It requires at least two locked views and records the median angular residual, pixel discrepancy and frame-to-frame direction-change error. The provisional gate is 1.5° on three consecutive measurements. Missing evidence or a gap over 160 ms breaks the streak. Missing reports, insufficient views and missing locks remain explicit. The six lenses here share one centre and do not provide independent range measurements.

The test changes one A320neo report at 9.75 s. See Results/Integrity.png and Results/Integrity/summary.json for the threshold sweep, timing and nominal counts. A four-frame lag represents stale positions stamped at current frame time. Optical dropout masks six post-tracking frames. It does not simulate tracker reinitialization. The radial control increases range by 40 m without changing the predicted bearing. `check_integrity.py` uses truth only after scoring to audit the established associations. The simulated report refers to a bottom-centre mesh anchor, while optical positions use motion centroids. Expect a nonzero nominal residual. This short synthetic regression cannot establish field performance, a calibrated alert probability or aircraft type recognition.

`python sensitivity.py` reuses the locked observations to sweep fixed horizontal offsets from 0 to 60 m at bearings spaced 5° apart. Results/Sensitivity.png shows the first alert time. Results/Integrity/sensitivity.json distinguishes no alert from a zero-second delay. Bearings are relative to true north. This sweep holds every image fixed, so the grid cells share the same optical errors. Repeating the same images cannot estimate independent-trial probabilities.

## Coverage across the flight circuit

The phase comparison uses a frozen model for 30 clips, five aircraft and six flight phases. Each clip contains 30 frames. The first seven populate the image history, the next eight establish association and the last 15 test whether at least two cameras contribute angular evidence. Report positions are generated offline after detections have been saved. A second comparison introduces a simulated 40 m east report displacement from frame index 18. It reuses exactly the same pixels and locks. These are synthetic trials with one site and approximate flight models. A geometrically projected position may be hidden by an obstacle. No measurement is an absence of evidence.

* Coverage chart (<code>Results/Coverage/Coverage.png</code>) and machine-readable results (<code>Results/Coverage/comparison.json</code>)
* Six wide cameras (<code>Results/Coverage/standard/Sightlines.png</code>) and higher resolution (<code>Results/Coverage/detail/Sightlines.png</code>)
* Runway lenses using the cube (<code>Results/Coverage/pair/Sightlines.png</code>) and independent renders (<code>Results/Coverage/direct/Sightlines.png</code>)

The local archive stores per-frame hits and a single PNG from each window. Existing capture folders are protected from accidental replacement. Repeat analysis with `python range_score.py standard` or substitute `detail`, `pair`, `direct`. Run `python sightline.py standard detail pair direct` to estimate obstruction on the chosen frame using the actual binary tile geometry. Numba is used only for this geometry check. The comparison to other frames uses a median background. It is separate from inference. `python pair_alignment.py` reprojects cam5 to cam0 in both narrow configurations. `python coverage_report.py` collects the four summaries. `python check_coverage.py` verifies the archive, sensor layouts, track identities and report isolation. The admission criteria and thresholds are test settings, not certified performance limits.

In the initial comparison, the 1024 px shared-cube runway pair produced monitoring measurements in 140/450 frames, including 75/75 climb frames. The separately rendered pair resolved finer details, but yielded measurements in 105/450 frames at higher latency with this classifier. The higher-resolution all-wide layout yielded 136/450. None of the four configurations established measurements during bank or approach. Preserve these limitations when interpreting the results. The shared cube and co-located axes can correlate sampling errors across lenses.

## Named pass studies
Run from the project root with the local CPU version of PyTorch available. Each clip resets motion history and the first seven images are warm-up. The initial two studies yield five 20-frame passes. The separate fine study uses three 2048 px exposures per pass for optics comparisons. These jobs leave the default integrity capture alone. Reusing a study name replaces that study's outputs. The schedule is under Data/Studies, raw frames under Sim/Saved/Optics/Sequence_NAME and validation under Results/Studies/NAME. The built-in limit is 12 named studies and 400 million sensor pixels per run.

```powershell
python sequence.py --study light --passes light --cube 1536
python sequence.py --study jets --passes jets --cube 1536
python sequence.py --study fine --passes fine
python study_images.py light jets fine
python resolution.py
python learn.py
python evaluate_studies.py
python compare_monitor.py
```

Results/Resolution.png compares matching sensor directions and times. Results/Closest.png magnifies actual sensor pixels. Teal boxes mark CNN-filtered proposals and orange boxes mark reference support. study_images.py checks a separate background capture for image changes of at least ten levels in any RGB channel inside projected hull bounds. A support label requires three changed pixels and no overlapping envelope. The reference image is for creating training targets and post-hoc scoring only. Moving shadows and subpixel targets can confound this test.

proposals.ImageTracker takes an ordered OpenCV BGR atlas at each step. Pass a proposals.Classifier instance for learned filtering. Each classifier input is a 24 px crop of local brightness and two signed temporal differences. Model inputs exclude position, identity, calibration, report and reference images. The small CNN learns an aircraft proposal score, not an aircraft type. Weights use local numeric arrays. Train on the C172P, DA42 and B739 pass clips and evaluate separately on the DA62 and A320neo clips. The same five aircraft are present in all clips and only one site and lighting condition are represented. This tests held-out times within a synthetic scene. Scores are uncalibrated and do not establish generalization to unseen aircraft or field images.

## Optional faster preview
Use `-OpticsLayered` in standalone game mode with a stationary, co-located rig and a fixed scene. The GPU caches the full static radiance and depth cube, then renders the fleet and resolves occlusion before filtering each pixel. A changed eye position or a weather command forces a refresh. Each additional camera centre costs another capture. Aircraft shadows on static scenery are absent. Lighting or scenery changes made outside the API can be missed. Full rendering remains the default and is always used for study exports. Cube sizes above 1536 use the full renderer.

Run `python verify_live.py`, then `python verify_live.py --layered`, then `python check_layers.py` with the game closed. Compare Results/LayerComparison.png, Results/Studies/layers.json and the corresponding live timing files. The silhouette and whole-frame tests are separate. The latter includes off-target shadows. Speeds describe the game loop with six GPU sensors, excluding a continuous CPU readback and model inference.

## Matched daylight study
Run with the editor closed. Each named study uses the same 16 times, optical rig and fleet, plus its own background reference. The inference side receives only RGB. The comparison program checks the realized weather and paired metadata, then evaluates the last nine frames against projected reference differences. It uses the saved proposal model from the earlier closest-pass study. The resulting lens counts include overlapping views of the same aircraft.

```powershell
python verify_controls.py
python verify_controls.py --layered
foreach ($mode in 'reference','haze','late') {
    python sequence.py --study "sky_$mode" --weather $mode --start 10.29 --frames 16 --fps 12 --cube 1280 --edge 1024
}
python daylight.py
```

Presets live in Data/daylight.json. Results/Weather.png and Weather_layered.png compare pause, haze and reset on one frozen view. Results/Daylight.png shows the same aircraft and instant under three settings, with an enlarged sensor crop. Results/Studies/daylight.json records reference support and matched proposals. A three-pixel support requirement can exclude the dimmest targets, so compare target counts alongside match rates.

## Faster rooftop preview

The refresh comparison (<code>Results/Profile/warmup/Refresh.png</code>) shows a measured clear-to-cloud sample gap of 2.42 s after reducing repeated captures, down from 11.50 s on this PC. That gap includes several warm-up reads. The first settled response after the command took 2.23 s. For a cached preview, wait for `settled` after changes. The clock allows 24 frames for cloud changes and 36 for daylight or haze. Reproduce with `python profile_approach.py warmup` and `python check_warmup.py` against the saved scene revision. The pixel comparison depends on the archived clear view and will change if the scenery is rebuilt.

For interactive checking of aircraft motion against a fixed sky and airport, run

```powershell
python lab.py --demo --seconds 120 --start 233 --approach-pair --direct --layered --cache-direct --paired-motion --clouds broken --edge 1024 --cube 1536 --grid 2 --hz 12
```

This configuration spends extra time at startup loading tiles and rendering a background for each viewpoint. One wide cubemap and up to two dedicated perspectives hold fixed sky, airport color and depth. Every frame renders the five aircraft separately and checks their depth at each source texel before filtering. Aircraft hidden by buildings should remain hidden. Additional narrow perspectives use full rendering. The observed per-camera field `cached_detail` shows which lenses have dedicated caches. Changing position, aim, FOV, daylight or clouds refreshes affected backgrounds. In this mode changing the rig continuously can be expensive. Use `--layered --direct --cache-direct` together, or pass `-OpticsLayered -OpticsDetail -OpticsCacheDetail` to the game.

The preview freezes clouds in the background and omits moving shadows on the ground. Flying inside or above clouds can give incorrect occlusion. Do not use it for radiometry or as the reference image for a research comparison. Remove both `--layered` and `--cache-direct` for full rendering. The ordinary six-wide launch command remains unchanged.

Results/Profile/Comparison.png compares a fixed instant across builds. Snapshot is the current preview. The two intermediate implementations are included for diagnosis. Frame rates describe a short development run on this PC, excluding startup. Timing samples and any skipped serials appear in the profile files. See Results/Profile/exercise for the separate yaw, lens, translation, haze and restored-camera checks. Run `python detail_exercise.py` and `python compare_direct.py` to verify the saved recordings. The live summary in Results/Streams/lab.json stores counts for the full run and median and 95th-percentile latencies over at most the last 4,096 observed frames.

### Live timing and pacing

To prioritize fresh imagery with a stationary rig on this PC, try

```powershell
python lab.py --demo --seconds 120 --start 449 --fisheye-fov 135 --fisheye-pitch 25 --paired-motion --edge 1024 --cube 1536 --grid 2 --hz 12 --layered --paced --low-latency
```

`--paced` (game flag `-OpticsSampleOnly`) skips optical draws on ticks between requested frames. The simulation still runs on every game tick. `--low-latency` sets r.OneFrameThreadLag to zero. Layering has the visual tradeoffs described above. Omit `--layered` for moving shadows. Pacing can increase interval variation when the GPU is near capacity. Read capture timestamps instead of inferring them from the requested frequency.

Live timing (<code>Results/RingProfile/Live.png</code>) compares nine 18-second runs of the same aircraft circuit and 135° optics with six 1024 px cameras. Full redraws at 12 Hz delivered median / p95 age of 232 / 243 ms from the start of the game tick through analysis. The command above delivered 12.0 Hz at 68 / 75 ms and a 76–91 ms capture interval (p05–p95). At 24 Hz with the same settings, 23.9 Hz reached analysis but intervals varied from 10 to 72 ms, with 69 / 96 ms age. Prefer 12 Hz for this use if regular spacing matters. Zero producer drops or internal reader gaps across these short runs. External HTTP readers can still miss frames. The concurrent frame API exercise received all single-lens serials and skipped one atlas serial after postponing PNG compression. It saw 342 published, zero dropped and two pending at shutdown. None of these timing results establish long-duration stability.

Run `python lab_timings.py` to verify and rebuild the table from the preserved logs and summaries. `python ring_profile.py` covers fixed simulation steps separately. Performance results are specific to the hardware, assets and scene used here.

## Volumetric sky

Add `--clouds scattered`, `--clouds broken` or `--clouds dense` to lab.py. The default remains clear. To change the layer during replay, send a complete JSON object to `POST /v1/clouds/site`, or use `set_clouds` over MCP with the additional field `"id":"site"`. The equivalent loopback UDP packet adds `"kind":"clouds","id":"site"`.

```json
{"t":1,"coverage":0.68,"density":1,"base_m":1400,"thickness_m":1900}
```

Use increasing t. Coverage ranges from 0 to 1, density from 0.01 to 3, cloud base from 150 to 10,000 m and thickness from 100 to 7,500 m. Zero coverage turns off the layer. These are simulated controls. Coverage sets a bias on the material and does not equal a measured fraction of sky. Density multiplies the default extinction setting. Check `weather.clouds` in the observed state and wait for settling after changes. Native cloud rendering can evolve while aircraft are paused. Clear the sky before a test requiring a stationary background. The cached scenic layer is for previews and may freeze the sky. Narrow direct views in full rendering mode cost additional GPU time.

See Results/Clouds/tuned/Sky.png for an actual six-stage trial. Run `python check_clouds.py` to verify seams and restoration on the saved images. The initial Results/Clouds/test set is a deliberately retained failing case. To repeat the bounded 16-frame capture, use `python sequence.py --study sky_clouds --weather reference --clouds broken --start 10.29 --frames 16 --fps 12 --cube 1280 --edge 1024`. This additional named slot allows up to 32 frames at 1024 pixels per camera. Use `python sequence.py --study sky_clouds --validate` to recheck the existing export. Do not treat sky motion against a single saved background as an aircraft mask.

## Faint aircraft on approach

For a static rig with two dedicated narrow renders and four 190° fisheyes, try this alternate research setup.

```powershell
python lab.py --demo --seconds 60 --edge 1024 --cube 1536 --grid 2 --direct --approach-pair --paired-motion --start 237
```

This selects 30° circular views with centers at 241° and 246° true, looking up 0.75° and 1.25°. The other four cameras cover the horizon. The ordinary start command retains six wide views and the original classifier. The narrow views cost extra render time. The 1024-pixel comparison averaged roughly 8.4 Hz on this machine, despite a requested 12 Hz.

The optional paired-motion path lowers the initial change threshold from eight luminance levels to two. It accepts either a positive result from the existing patch model or second-hit motion supported by the direction of a one-to-one match in another co-located lens. The detector uses realized camera calibration and pixels before the measurement channel is queried. The `score` field is still the raw appearance output. Inspect `route`, supporting camera indices in `support`, and `motion_only_views`. By default the centers must coincide within one millimeter. With a nonzero launch radius or `--multi-cube`, the pairing step accounts for the small separation described below. Changing camera configuration resets the tracker. Use unit history stride. Co-located sensors can share rendering artifacts, and these matches do not determine range. Retain the trusted eight-frame acquisition period for the report monitor.

Results/Approach preserves the actual 30 development clips in a bounded, lossless, monochrome format. Every preview is also in color. Use `python check_approach.py` and `python approach_report.py --dev` for local checks. To regenerate a specific development result, run `python approach_score.py paired`, substituting `network`, `motion` or `sensitive` for the other three paths. This replaces only the named analysis. Each uses 30 images from each 42-frame clip, excluding 12 history frames. Seven warm up the tracker, eight acquire identities and 15 support measurement. The final 12 also replay the identical optical results against an eastward shift of 40 m on a single simulated report. A shift that produces a small angle need not trigger the 1.5° persistence rule.

The additional transfer runs compare two frozen paths on the same live color frames at different times in each circuit. They retain one color preview per window, per-frame detections, calibration, clocks and separate post-hoc scores. The aircraft models and scene remain the same. The test scripts reserve their output slots to prevent accidental replacement. See PROGRESS.md for scope, noise settings and outcomes.

The frozen two-path experiment in Results/Approach/Comparison.png also shows the cost of including weak proposals. When noise was added, the original paired path had 4,247 unmatched proposals out of 7,776. The current live option additionally requires a matching lens whenever the motion peak is only three levels. Reapplying this rule to stored tracks reduced unmatched proposals to 491 of 4,014. The guard is exploratory and was designed after looking at these frames. Run `python approach_guard.py` to regenerate the separate guarded folders. The exposure model used 8,000 electrons per unit signal with three electrons of read noise. No validation on real aircraft footage has been performed.

## Per-eye optical response

Same-instant comparison (<code>Results/LensResponse/Bench.png</code>) shows the A320neo at the same pose under three settings. Add `--response 0.42 0.85 1.1 0.38` to lab.py to simulate moderate losses across all six cameras. No additional optical loss is enabled by default. The parameters are illustrative stress tests, not laboratory measurements.

Update one eye from any local adapter using `POST /v1/response/cam0`, MCP `set_response` with id cam0, or a local UDP packet with kind response and id cam0. The HTTP body is

```json
{"t":2,"sigma_center_px":0.42,"sigma_rim_px":0.85,"falloff_ev":1.1,"fringe_px":0.38}
```

Use an increasing timestamp per eye on this channel. The four values, in command-line order, specify center and edge Gaussian sigma (0–1.6 sensor pixels), edge light loss (0–4 stops), and radial red image displacement at the rim (−2 to +2 pixels). Blue moves the other way. Green follows the recorded calibration. Set all four to zero for the original image path. Read the realized values under the corresponding camera in the frame metadata. A camera without a response command omits them and has zero additional loss. Lens response changes reset the affected image history with `--isolate-cameras`, or all histories otherwise.

The normalized radius uses the smaller of the calibrated angular rim and half the sensor width. Both sigma and light loss interpolate with radius squared. The GPU applies falloff to the linear signal after ray and temporal integration, makes horizontal and vertical 11-tap Gaussian passes, then resamples the color channels. The model approximates image-space optical blur after pixel integration. It does not trace an actual compound lens. No mixing is allowed between adjacent camera images. The optional shot and read noise and tone curve are applied last. A flat response avoids both scratch textures.

`python response_capture.py` replaces the bounded offscreen test in Results/LensResponse/Bench. `python response_check.py` checks the saved outputs and `python response_gallery.py` rebuilds the comparison. The test varied six fields from 48° to 220°, including two direct perspectives and displaced principal points. The CPU comparison inverted the original quantized image, excluded neighborhoods with saturation and checked 14,429,354 in-gate pixels over 19 active cases. The largest 99th-percentile error was 1 of 255 per channel and the absolute maximum was 5. All 17 unmodified or restored views were pixel-identical. Eight malformed or stale commands were rejected by the game.

### Field and response together

Matched sensitivity table (<code>Results/LensResponse/Sensitivity.png</code>) and raw summaries (<code>Results/LensResponse/metrics.json</code>) cover 15 trials of 900 consecutive six-camera frames in 30 separate clips each. The five layouts use the second schedule described below. Each clip contributes 15 scored moments after warmup and acquisition. The four repeated reference layouts reproduced all 3,600 per-frame observation lists and all 120 retained photos. Each comparison preserved event times, geometry and calibration outside the four response parameters. No shot or read noise was added.

| Full field and elevation | Projection | Clear | Moderate | Strong |
|---|---|---:|---:|---:|
| 135° at +12° | Equidistant | 261 | 180 | 113 |
| 135° at +25° | Equidistant | 278 | 194 | 103 |
| 160° at +12° | Equidistant | 260 | 177 | 104 |
| 160° at +12° | Equisolid | 277 | 182 | 98 |
| 190° at +12° | Equidistant | 237 | 125 | 93 |

Entries count moments with supported tracks out of 450. The 135° tilted geometry kept 194 moments and seven supported shift-only alert clips under moderate losses. The 190° ring retained 125 moments and four such alerts. Under strong losses the smaller tilt had more supported moments but fewer supported shift-only alerts than the steeper 135° setup. Low residuals on accepted tracks can hide severe losses in availability. None produced nominal alerts on these clips. These tests cannot resolve small differences reliably or predict field performance.

Run `python response_score.py` for the summary or pass an existing trial name like `tilted_mild` to recheck that capture. For a fresh campaign in an independent result directory use `response_run.py` with its ordered `jobs`, one process at a time, starting at `tilted_clear`. Keep all hashed inputs unchanged throughout.

## Choosing the fisheye field of view

See camera views and aircraft crops (<code>Results/Fisheye/Views.png</code>), field comparison (<code>Results/Fisheye/Tradeoff.png</code>), flight phases (<code>Results/Fisheye/Phases.png</code>) and losses (<code>Results/Fisheye/Losses.png</code>). These are full circular angles. At 1024 px the equidistant 90° lens gives 11.38 pixels per degree of radial angle and 190° gives 5.39. In the same A320neo taxi frame the projected silhouette shrank from 38.6 to 18.3 px. The narrower lens sometimes resolved small aircraft better but frequently cut off a second sightline.

| Full field | 90° | 120° | 150° | 160° | 170° | 180° | 190° | 210° | 220° |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Two-lens sky, before obstructions | 34.3% | 86.8% | 99.7% | 100% | 100% | 100% | 100% | 100% | 100% |
| Supported moments of 450 | 89 | 84 | 101 | 101 | 102 | 101 | 102 | 99 | 100 |
| Nominal alert clips of 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Shift-only alert clips of 30 | 5 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |

The fixed +12° ring has similar support across 150°–220°. Keep the 190° baseline for comparability. Try 160° or 170° for larger subjects with full geometric sky overlap. At 190°, 333 of 450 moments had fewer than two image matches and another 15 failed lock acquisition. A wider field alone cannot fix this. On the DA42 outbound clip 120° supported 11 of 15 and 190° supported none. The A320neo climb showed the reverse at 0 and 15. These are correlated moments in a small synthetic test. They cannot establish a reliable operational threshold or a best real-world lens.

Use `--fisheye-fov 160` in lab.py to set all six fields or `--fisheye-fov 120,190,120,190,120,190` to specify cam0 through cam5. The elevation is absolute with respect to the rig. The yaw is added to all six original azimuths. The launch overrides leave Data/rig.json unchanged.

```powershell
python lab.py --demo --seconds 20 --start 233 --fisheye-fov 135 --fisheye-pitch 25 --paired-motion --edge 1024 --cube 1536 --grid 2 --hz 12
```

### Matched trial protocol

All trials used the same 30 scheduled events across five airframes, six 1024² eyes, a 1536² source per cube face, 2×2 integration, EV 14, fixed daylight and no added noise. The test runner advances by exactly 1/12 synthetic second per frame. Its throughput does not measure live frame rate. We verified 900 consecutive samples per setting in 30 separate windows. A failed seek is retried in full. Each window keeps the original six-camera PNG at index 19, realized calibration and observations on all 30 frames. The CNN receives only image data. Scoring uses seven history frames, eight trusted association frames and 15 scored frames. The shifted case adds 40 m east to the subject report from index 18. Both passes use the same frozen detections. A supported moment needs two locked tracks independently matched one-to-one to complete projected hulls. The cameras share a center so their agreement supplies no ranging baseline. Three consecutive angular residuals above 1.5° trigger an alert. Shift-only means the altered case alerted and the nominal case did not. Zero nominal alerts includes long periods without usable measurements.

For offline review run `python fisheye_score.py 90 120 150 160 170 180 190 210 220` then `python fisheye_gallery.py` and `python fisheye_breakdown.py`. A fresh capture uses `python fisheye_run.py 190` first, followed by the other angles one at a time. Completed captures cannot be overwritten. Use a separate copy for independent repetitions. The design manifest records hashes of the rig, track file, model and selected program and scene files.

### Pitch and occlusion

Overlap (<code>Results/Fisheye/Overlap.png</code>) and modeled horizon (<code>Results/Fisheye/Horizon.png</code>) separate angular overlap from obstructions. For six optical axes 60° apart, tilting to +25° nearly minimizes the field needed to cover directions from −4° to zenith twice. A 135° field leaves 2.50° of geometric margin to the second lens. At the modeled mast the 1 km ray test gives 99.35% of the upper hemisphere with two open views and about 54% over the −4° to +5° strip, including rays intercepted by ground. This is synthetic visibility with a distance cap. It says nothing about whether a tiny aircraft generates usable contrast.

### Faint targets and tilted lenses

Use the 135° / +25° command above as a candidate when the rig is stationary. Paired observations (<code>Results/Fisheye/Guarded.png</code>) and layout comparison (<code>Results/Fisheye/Tilt.png</code>) show the results on the matched 30 windows. Guarded motion allows weaker changes supported in angle by another lens. The two trackers saw identical images within each run.

| Layout | CNN support | Guarded support | Guarded ≥12/15 | Guarded shift only |
|---|---:|---:|---:|---:|
| 190° at +12° | 102 | 313 | 20 | 11 |
| 135° at +12° | 110 | 304 | 20 | 10 |
| 135° at +25° | 109 | 329 | 21 | 11 |
| 140° at +25° | 111 | 314 | 20 | 10 |
| 135° at +25°, turned 15° | 113 | 330 | 21 | 10 |

Support is out of 450 moments. The last two columns count clips out of 30. No nominal clips alerted. The independent repeat at 190° reproduced all 900 CNN observation lists and 30 retained PNGs pixel-for-pixel. At 135° / +25° the guarded tracker got 337 measurements, of which 329 matched two locked hulls. The one-moment difference after turning the ring is weak evidence for a distinct aim. Shared moving clutter can generate paired motion, and a recovered bearing alone cannot identify the aircraft model. The approach clips are still difficult.

Run `python tilted_score.py repeat low balanced reserve phase` after capturing those names with tilted_run.py, then `python tilted_gallery.py` and `python paired_gallery.py`. The matched design uses a common source manifest within the original capture series. Keep research captures immutable.

### Transfer to other parts of the flight

Results across eight layouts (<code>Results/FieldTransfer/Transfer.png</code>) and matched aircraft pixels (<code>Results/FieldTransfer/AircraftPixels.png</code>) use 30 new windows on the same routes. A 135° equidistant field at +25° gave 278/450 supported moments, 160° equisolid at +12° gave 277, and 190° equidistant at +12° gave 237. Both alternating 120°/190° arrangements yielded fewer supported moments than the first two settings. The 135° and equisolid options sustained two views in 19 of 30 clips. The very small difference between them does not establish a winner. The field alone cannot describe how a lens samples an aircraft near its edge.

The figure's shift column is stricter than the first study. Every contributing frame in the three-frame anomaly gate needs two geometric matches as well as a valid angle. Both leading configurations had seven such clips and no nominal alert clips. Each subject contributes one example per phase, with unknown external validity. A 40 m change nearly along the viewing direction may produce very little angular displacement.

Terrain audit (<code>Results/FieldTransfer/terrain_audit.json</code>) uses 998,676 rays to the modeled aircraft hull vertices on the two schedules, with foliage alpha and a 2 cm endpoint tolerance. In the second set 354 moments had all sampled points clear, 81 were partial, and 15 had every sampled point blocked. None of the eight layouts reported a supported match in those 15. These counts use hull vertices rather than area. The 135° candidate retained 227/354 on clear hulls. Ground or building occlusion cannot explain every miss.

For a fresh run use `python profile_run.py equidistant` followed by equisolid, stereographic, orthographic, wide, tilted, mixed and reverse individually. Analyze with `python profile_score.py` followed by all eight names, then run without arguments for the figure. Run `python field_pixels.py` with the same list then without it. Use `python visibility_audit.py trace first transfer` with both series available. This experiment uses the guarded tracker throughout.

### Metadata sensitivity

Incorrect camera metadata (<code>Results/Fisheye/MetadataError.png</code>) shows how wrong camera geometry and time alignment can create false discrepancies or suppress measurements. The paired image observations on 135° / +25° are held fixed. Only the comparison stage changes. When the assumed yaw shifted by 2° just after acquisition, 23 of 30 clips alerted despite correct aircraft coordinates. When the same error was present during acquisition, only 144 of 360 moments yielded an angle, down from 269. Twelve clips alerted. A lower alert count here partly reflects failed association. Use `python calibration_study.py` to reproduce the comparison.

The study models an **unannounced** error. Sending a deliberate calibration change to the live testbed causes the tracker to clear its existing locks. The lag test samples each aircraft at an earlier time and labels the report as current to simulate an uncorrected offset. Known timestamps should be aligned by the normal report buffer.

### Per-camera calibration

Set an entire model using `POST /v1/calibration/cam0` or local MCP `set_calibration` with an additional `id`. Each sensor has one shared increasing timestamp for lens and calibration commands. The full packet supplies `t, fov, ev, cx_norm, cy_norm, focal_norm, k1, k2, k3, k4`. For a square image of N pixels, use (cx + 0.5) / N and (cy + 0.5) / N with the origin at the center of the first pixel. Set focal_norm to f / N or zero to fit the chosen field inside the circular aperture. The angular law is r = f θ (1 + k1 θ² + k2 θ⁴ + k3 θ⁶ + k4 θ⁸), with θ in radians. A simple lens command resets the focal length to auto and preserves the principal point and coefficients. Supply a new complete calibration when changing lens families.

For a square zero-skew OpenCV fisheye calibration with equal focal lengths try `python import_lens.py Results/Intrinsics/example.json`. It prints a JSON request to standard output and a clipping check separately. It sends nothing. Supply the optical field in degrees independently of K and D. A smaller focal length can leave unused sensor area. A larger focal length or shifted principal point can clip angles before the requested field. This converter rejects anisotropic matrices and unstable inverses. The included example is synthetic.

For the four analytic projection models use `--projection equidistant`, `equisolid`, `stereographic` or `orthographic` with an explicit `--fisheye-fov`. Orthographic is limited to 170° for a stable inverse. Angular sampling (<code>Results/Intrinsics/Scales.png</code>) shows how pixel scale varies by direction. At the edge of a 160° lens at 1024 px the radial scale ranges from 1.58 to 9.07 px per degree for these models. The scale along the rim is about 9.07 px per degree in all four. Optical sampling and the resolution of the underlying scene are separate limits.

## A six-lens mount with separate optical centers

For the 12 cm mounting radius, try the following combination. It places adjacent eyes 12 cm apart, opposite eyes 24 cm apart. The default common center is preserved at radius zero.

```powershell
python lab.py --demo --seconds 120 --start 449 --scenic --airline --ring-radius 0.12 --fisheye-fov 135 --fisheye-pitch 25 --planar --layered --low-latency --paced --paired-motion --edge 1024 --cube 1536 --grid 2 --hz 12
```

The radius is measured horizontally in the local mount plane. The six offsets rotate with the azimuths. The limit is 25 cm. Each realized camera reports its own ENU eye and optical axes. The image placement check (<code>Results/Mount/Placement.png</code>) uses 157,769 positions on nearby modeled surfaces. It fits distance from the mount center by comparing the rendered images with geometry projected under different assumed radii. For this 120 mm example each of the six eyes minimized the difference at 120 mm on the 2 mm search grid. That is a consistency check against the virtual geometry. The actual rooftop installation still needs measurements.

With `--multi-cube` or a nonzero launch radius, paired motion permits a small parallax displacement between stationary eyes up to 50 cm apart. The algorithm searches for the smallest angular discrepancy along the ray from 75 m to infinity in both directions. The worse of the two minima goes into the usual one-to-one assignment. No aircraft state, report or range measurement enters this step. Very close targets can be missed. Do not treat the result as a reliable stereo range.

With `--planar` the GPU samples each eye from a separate perspective render, one degree wider than its configured circular field, then maps rays through that camera's fisheye model. This applies through 145° full field. Wider settings require cubes. The cached version keeps the scenery for each view and renders separate aircraft depth and radiance. Each perspective has fewer samples per degree near the optical axis than the source cube at 135°. Aircraft measurements can be lost even when the scenery looks similar. A fast preview is useful for aiming. Use the full render path for controlled comparisons.

### Speed on this computer

The live timing comparison (<code>Results/Scenery/Timing.png</code>) uses the enhanced airport, low-latency mode, a requested 12 Hz and 18 seconds per run. Caching one 1024 px cubemap per eye reached 11.83 Hz and a median of 85 ms to complete analysis. The 1536 px version reached 11.44 Hz with 125 ms median and 229 ms p95. For perspective sources, pacing reduced median age from 83 to 63 ms. All these cached separate-eye runs had zero serial gaps at the observer. A slower publisher still delivers fewer samples. The uncached separate-eye run delivered 2.36 Hz. Scene refresh, temperature, other workloads and viewer overhead can change these numbers.

```powershell
python lab.py --demo --seconds 120 --start 470 --scenic --airline --ring-radius 0.12 --fisheye-fov 135 --fisheye-pitch 25 --layered --multi-cube --low-latency --paced --paired-motion --edge 1024 --cube 1024 --grid 2 --hz 12
```

The command starts the five aircraft and synthetic nominal reports, with the 737 approaching the mast. It omits additional blur and noise. Use a new trial for measurement after any live adjustment.

### Optical support at a 12 cm radius

Ten mount trials (<code>Results/Mount/Comparison.png</code>) compare the same 900 sample times per layout on the enhanced site. Five climbs (<code>Results/Mount/Details.png</code>) and difficult targets (<code>Results/Mount/Difficult.png</code>) use the original archived pixels. Six separate cubemaps retained more fine detail than the six perspective views.

| Setup with moderate losses | Two-view moments / 450 | Error p95 on supported moments | Eligible clips / 30 | 40 m alert cases / 360 |
|---|---:|---:|---:|---:|
| Common center, 135° at +25° | 198 | 0.77° | 14 | 108 |
| Separate centers, 135° at +25° | 167 | 0.80° | 12 | 93 |
| Common center, 190° at +12° | 125 | 0.86° | 8 | 78 |
| Separate centers, 190° at +12° | 123 | 0.87° | 8 | 78 |
| Cached perspective per eye, 135° at +25° | 125 | 0.82° | 9 | 72 |

The directional comparison (<code>Results/Integrity/Fields/Sensitivity.png</code>) reuses each clip at twelve horizontal directions separated by 30°. The first 18 frames include warm-up and acquisition. The 12 remaining frames model one second of shifted synthetic reports. An eligible clip has at least three consecutive supported moments after the change. A counted alert requires three such moments above 1.5° and no nominal alert. Changing report direction does not create additional independent image samples. Compare rows within each schedule only. Both tilt and field change between the 135° and 190° settings. There were no nominal alerts in these clips, but most of the time there was no reliable lock.

Run `python mount_score.py`, `python mount_gallery.py` and `python field_integrity.py` to refresh the overview using existing scores. Each completed capture retains hashes, observed calibration, one lossless atlas per clip and all image observations. Acquisition sources (<code>Results/Mount/AcquisitionSource.zip</code>) preserve the earlier code for the matched comparison. The current service has additional live controls.

### Changing all six cameras during playback

Keep the lab open and run one command at a time from a second terminal. The first two presets use separate optical centers. The final command returns to the original common center. Use `--preview` to inspect the complete command without sending it.

```powershell
python ring_control.py --fov 135 --pitch 25 --radius 0.12
python ring_control.py --fov 190 --pitch 12 --radius 0.12
python ring_control.py --fov 190 --pitch 12
```

A comma-separated list changes all six fields individually. The form `--fov 135,160,135,160,135,160 --projection equisolid --phase 10 --pitch 23 --radius 0.12` also rotates all six positions and headings clockwise by 10°. This replaces all six lens models and relative camera poses. It preserves per-eye noise and optical response. Avoid an independent pose writer during the change.

The local MCP tool `set_ring` and HTTP `POST /v1/ring/rig` take the same JSON payload. Use a timestamp above all prior camera and calibration commands. The CLI selects one automatically from the local bridge.

```json
{"t":50,"fields":[135,135,135,135,135,135],"pitch":25,"phase":0,"radius_m":0.12,"ev":14,"projection":"equidistant"}
```

For six independent poses with custom coefficients use `POST /v1/layout/rig` with the same `t` and six objects in `cameras`, ordered from cam0 to cam5. Each row has the six camera pose values and nine calibration values without a time field. The bridge transmits one complete UDP datagram. Unreal checks the whole array before changing any sensor. Sending the datagram does not prove delivery. Verify the resulting `layout_stamp` and camera geometry from a fresh image header. Later single-eye commands can supersede a row without changing the last ring stamp. An optical cut needs a new tracking history.

Layered mode supports `--multi-cube` for one cached HDR and depth cubemap per distinct optical center. When used with `--planar` the narrow views still take the perspective path. For equal source sampling across fields omit `--planar`. Memory grows with the number of positions and the square of `--cube`. Moving the rig invalidates the static views. Use the uncached renderer to evaluate moving shadows.

## Matched fields on a physical ring

Thirteen full field angles (<code>Results/Physical/Fields.png</code>) from 105° through 210° use the same six virtual positions with 12 cm radius and +25° elevation. Compare actual sensor crops (<code>Results/Physical/Samples.png</code>), geometric coverage (<code>Results/Physical/Coverage.png</code>) and the trial table (<code>Results/Physical/Trials.csv</code>). The complete records (<code>Results/Physical/Results.json</code>) include each clip, each angle and the effects of omitting one phase or aircraft. The matched measurements use the enhanced tiles, 42 parked aircraft, six cached 1536 px sources, 1024 px sensors, 2×2 sampling, EV14 and the moderate response below. For live viewing the default rooftop shortcut uses 1024 px sources and leaves added optical losses off.

```powershell
python lab.py --rooftop --demo --monitor --cube 1536 --response 0.42 0.85 1.1 0.38
```

135° and 140° retained 166 and 165 of 450 two-track measurements. A one-moment difference is inconclusive. Removing the DA42 switches their order. The +25° geometry gives 135° an overlap margin of 2.497° and 140° a margin of 4.997° over the tested elevation band. At 12° tilt, 135° scored 179 but misses the zenith by 10.5°. The 190° and 210° views scored 119 at +25°. **None of the thirteen uniform rings confirmed a subject on final in these clips.** With simulated noise, the ordering can change.

Each layout uses 30 windows of 30 frames at 12 simulated Hz. Frames 0–6 build history, 7–14 acquire associations with clean simulated reports, 15–29 are scored. From frame 18, only the comparison report can shift. A sustained case needs three post-change residuals above 1.5° with two matched tracks and no nominal alert. The 40 m counts cover twelve horizontal shifts per clip. Reusing the same tracks across shifts creates correlated observations. A missing observation cannot establish that a report is correct.

Use `python cache_trial.py verify 135` for a retained run. `python physical_summary.py`, `python physical_stress.py` and `python physical_gallery.py` regenerate summaries from the individual archives. Source and noise checks (<code>Results/Physical/Stress.png</code>) change one factor at a time. The unit of the noise scale is electrons per linear signal unit. Noisy measurements use the same deterministic noise keys per camera and simulated time with 3 electrons RMS read noise. `buffered_trial.py` queues up to 18 frames for stepped trials. Offline timing includes the queue, so use the live lab to test real-time capacity. Sensor timestamps and archive checksums are verified before scoring.

## Runway lenses and mast height

Launch a timed six-camera session with the two dedicated approach views, four wide fisheyes, and a local report generator.

```powershell
python lab.py --rooftop --roof-layout approach --demo --start 229 --monitor
```

Use **A** to advance through airport layouts, **F** for uniform fields, **1–6** to view one eye, and **0** for all six. The keyboard numbers select cam0 through cam5. The dedicated renders are enabled when launching with `--roof-layout`. Each layout command replaces the six calibrated poses and fields together. The tracker reacquires after the change. For noninteractive output, replace `--monitor` with `--save-monitor`.

| Layout | Optical arrangement |
|---|---|
| ring | Six 135° fisheyes at +25° with 60° spacing |
| approach | Four 190° fisheyes at +12° and two fixed 30° views facing 241° and 246° true |
| sector | Four 190° fisheyes at +12° and two fixed 46° views facing 240° and 245° true |
| split | Same 30° views, two 150° lenses toward the runway extensions and two opposing 230° lenses |
| opposed | Same pointing as split with 190° instead of 150° and 230° |

The last two layouts use two opposing pairs. Each pair has a combined half angle of 190°, so the worse side of each seam has a 5° geometric allowance. This is an ideal bound on distant directions. Lens housings, noncentral optics, mechanical clearances and near-field occlusions are excluded. A 230° lens is an exploratory projection and has no calibrated physical counterpart here.

The saved mount remains 1.5 m above the estimated roof. For an elevated comparison append `--mast-height 6`. The change affects sensor origins only. The mesh sight lines (<code>Results/Mast/Visibility.png</code>) test representative hull vertices against local scenery, including alpha masks. The fractions are vertex counts. Parked and moving aircraft are excluded from that ray test. Matched camera observations (<code>Results/Mast/Comparison.png</code>) and approach crops (<code>Results/Mast/Approach.png</code>) use actual Unreal images. The changed approach views combine a different axis, angular sampling and source rendering method.

While running a named layout, a second console can issue `python airport_layout.py sector --height 6` and wait for realized calibration. To control the same experiment over MCP, use `set_airport_layout` with `{"preset":"approach","height_m":1.5,"t":20}`. Use a timestamp newer than any camera, lens or layout command. Check the returned sensor poses through `vision_calibration`. This assumes an unmoved rig at MicaPlex. The general purpose pose API supports other sites.

### Check what the image actually contains

Aircraft removal study (<code>Results/TargetEffect/base/Influence.png</code>) shows the original RGB, the same exposure with one target removed and their absolute difference. The tracker never sees the removal images. All 120 restored six-view images in the four original trials matched their retained pixels. Inside the projected hull plus two pixels, at least two complete views showed a channel change of three levels or more in 21/30 base, 24/30 clear, 21/30 broad and 15/30 cached-perspective instants. Associated subjects numbered 12, 19, 9 and 8. The removal includes any shadow difference. One instant per event cannot independently verify a whole track.

### Complete routes and optical limits

Projected aircraft sizes (<code>Results/Airport/Projected.png</code>) aggregate 3,720 seconds, one full locally timed circuit per aircraft. The per-second samples (<code>Results/Airport/Projected.csv</code>) give the size in pixels of the second largest full projection at the original mast. A zero means fewer than two complete hulls. Run `python route_sampling.py` to reproduce it. At 135° the hull spans at least six pixels in two views for 39.8% of the total sampled time. At 190° it does so for 23.1%. The 30° approach layout reaches 65.4%. This excludes obstructions, weather, motion blur and detection failures. Six pixels is a description of scale, not a recognition threshold.

Field comparison film (<code>Results/FieldFilm/FOV.mp4</code>) shows six alternative projections from one fixed position per shot. The poses match the individually rendered ring sensors in the still comparison (<code>Results/Physical/Samples.png</code>). All 36 sensor image checksums at frame 19 of the six shots matched the respective archived views before encoding. The circles and enlarged crops follow projected hulls for review. Run `python check_lens_film.py` to decode all 360 frames and compare the retained instants.

Tracking and range (<code>Results/Mast/Limits.png</code>) explains a failure to flag simulated position discrepancies despite successful observations. The five final approaches have median slant ranges of 2.37 to 5.79 km. A 40 m perpendicular displacement subtends about 0.40° to 0.97° at these ranges. The 1.5° decision threshold therefore misses these examples. The 30° pair retained 73 of 75 observations on final from the 1.5 m mast, with zero of 60 reported shifts supported at 40 m, 17 at 80 m, and 36 at 160 m. Test sensitivity separately from track availability.

### Checking a layout during flight

The offscreen `verify_airport.py` test launches a bounded local lab, observes the live monitor feed, cycles all five named configurations and returns to a 145° ring. It uses the same control functions as the viewer without opening a window. Runway view (<code>Results/Monitor/Airport/2_approach.png</code>) and split layout (<code>Results/Monitor/Airport/4_split.png</code>) are snapshots with the simulated noise scale set to 8,000 and adaptive motion enabled. On this PC the 38-second lab sampled 455 six-image sets at 11.97 Hz with no sequence gaps. Capture-to-analysis age was 103 ms median and 123 ms p95. The separate display client observed 432 transactions. It confirmed the changes in 118–163 ms. Reacquisition takes additional frames.

```powershell
python lab.py --rooftop --roof-layout ring --mast-height 6 --sensor-noise 8000 --adaptive-noise --demo --monitor
```

The complete lab defaults to simulated daytime. For the above tests, height changes only the camera poses. The higher-mast images (<code>Results/Mast/Runway.png</code>) show a roof obscuring the trainer roll when the optical center is low. The benefit varies by phase. Height and haze here are simulation controls. Roof access, structural feasibility, optics and safety require separate site evaluation.

**Local verification.** `python audit_testbed.py` checks the installation, motion and lens mathematics, mock API, command isolation and local image handlers. Add `--archives` to check the retained flight, timing, detection and video evidence. This reads saved captures and rewrites derived summaries. No new Unreal session is needed for the audit.

### Where the lenses put their detail

Angular sampling (<code>Results/Airport/Sky.png</code>) and the realized optical axes (<code>Results/Airport/Sky.csv</code>) use the calibration stored with the elevated trials. Run `python airport_sky.py` to regenerate them. Each quarter-degree grid cell shows the second highest radial sampling rate among the lenses containing the direction. For the simulated equidistant cameras this equals 1024 divided by the full field angle in degrees. A small angular target needs enough support in two images.

The 30° pair concentrates 34.1 radial pixels per degree on 1.81% of the solid angle from −4° to zenith. The 46° pair gives 22.3 over 4.15%. Elsewhere the approach and sector layouts depend on 190° fisheyes at 5.4 px/°. The opposed layout changes which wide sensors contribute and where a target falls within them, while leaving the ideal sampling map almost unchanged from approach. Edge blur, occlusion and tracking can distinguish these geometrically similar choices. The 135° ring gives 7.6 px/° across this entire band.

For the 135° ring, the gridded minimum clearance is 2.56°. The smaller analytic minimum of 2.497° includes boundaries that the cell centers miss. The map uses directions at infinity and does not account for mounting hardware or the 12 cm camera offsets at finite range. See haze examples (<code>Results/Mast/Haze.png</code>) for cases where the same projected direction gives a different image. At 6 m, reducing simulated fog density from 0.007 to 0.0005 improved two-view support from 196 to 270 for the ring and from 353 to 395 for approach, out of 450 each.

### Reproducing the paired comparisons

`python airport_trial.py verify transfer_ring` rescores the saved second schedule for the 135° arrangement. Substitute `transfer_approach`, `transfer_sector`, `transfer_split` or `transfer_opposed` to check other saved schedules. `python airport_score.py` rebuilds the layout table (<code>Results/Airport/Layouts.csv</code>) and phase comparison (<code>Results/Airport/Layouts.png</code>) from all available results. Each case contributes 15 observations in each of 30 clips. The second schedule changes the timing for every phase and aircraft. Each subject's windows exclude earlier sampled times. Repeated aircraft, weather, scenery and closely spaced samples limit generalization.

`python adaptive_trial.py verify noise65000_135` checks one of the experimental noise trials against its original calibration, input timing, per-frame noise keys and one stored 6-camera image per clip. `python adaptive_score.py` builds the filter comparison (<code>Results/Adaptive/Comparison.png</code>) and costs and counts (<code>Results/Adaptive/Comparison.csv</code>). Use `--adaptive-noise` with `--sensor-noise` to test this setting in the lab. It was developed after inspecting the masks on this dataset. Replaying other times or adding camera noise does not make these independent validation data.

In the 65,000 scale test the original detector withheld all 4,140 post-warmup lens images after exceeding its candidate limit. The optional filter allowed all views through. This yielded 109 and 105 supported moments out of 450 at 135° and 190° respectively. At 8,000, adaptive processing changed support from 76 to 102 at 135° and from 105 to 97 at 190°. The latter still reduced unmatched proposals from 765 to 68. A filter that suppresses clutter can also drop a true track.

With the two 8,000 adaptive runs, 661 and 673 of 690 measured processing times exceeded the 83.3 ms frame interval. These recordings ran under different host loads, so compare capacity on a fresh live session before choosing a rate. The stepped replay holds a 12 Hz simulated clock even if it takes longer to process. The reported 11.97 Hz above applies specifically to the shorter live run with 1024 px source views.

## Local MCP
Use Python as the command and the absolute path to optics_mcp.py as its sole argument in any [stdio MCP client](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports). The server supports the 2025-06-18 protocol, site_config, last_inputs, observed_scene, set_rig, set_camera, set_ring, set_lens, set_calibration, set_noise, set_animation, set_truth, set_poses, set_weather, set_clouds, set_replay, set_report, vision_frame, vision_calibration, vision_alerts and reacquire_tracks. Start lab.py or bridge.py before sending live inputs. Use UDP or HTTP for frame-rate traffic. The MCP layer is for orchestration. No global client settings are changed.

## Sources and limitations
- The runway reconstructions use the [FAA KDAB pilot handbook](https://www.faa.gov/flight_deck/pilot_info/dab.pdf) for nominal widths, [FAA local information](https://www.faa.gov/flight_deck/dab) for marking types and [Florida DOT](https://www.fdot.gov/aviation/airportslist/DAB) for the 690 ft displaced threshold. Eight runway sections, four field sectors and the campus share the original terrain facets. The 15.625 cm texture spacing is synthetic. Pavement.py approximates striping, concrete joints, brake streaks, blast pads and the two circuit taxi paths. This does not verify current pavement conditions, markings or taxi connections. The 16/34 alignment uses an approximate fit to local lidar intensity, with 50 cm texture spacing. The more detailed parallel strips take precedence at crossings. Use `python tiles.py --terrain-only` for surface changes and `python audit_surfaces.py` to compare triangles and UV coordinates. Results/Pavement.png shows the embedded textures.
- The local Cesium tileset reserves its glTF BLEND slot for two-sided depth-masked foliage with M_Foliage. Distant trees have crossed cutouts, and nearby crowns have spatially arranged leaf clusters and solid trunks. Two lines of narrow lidar returns near the research park have been approximated as wires on poles. Neither stem placement nor conductor geometry was surveyed. Use `python tiles.py --park-only` for nearby geometry, or `python tiles.py --region-only` for the district and horizon. Aircraft texture residency is enabled at assembly for reliable close-up imagery in offscreen captures.
- [USGS National Map imagery](https://www.usgs.gov/media/images/tnmcorps-national-map-imagery-layer) and 3DEP terrain. Exact requests are in Data/USGS/provenance.json. The returned GeoTIFF extent covers about 5.9 by 6.8 km. Results/Georegistration.png checks four runway ends and MicaPlex against the orthophoto. The top row uses the requested extent and the bottom uses the corrected extent.
- detail.py fits three roof planes and builds measured roof sections with approximated fixtures and metal finishes. Nearby canopy candidates come from local maxima above the ground, excluding classified buildings. The 3D foliage, height breaks and roof detail are reconstructions, with uncertain shapes and some false positives.
- The cache also includes a second USGS context image and DEM, with requests in Data/USGS/context.json. horizon.py stitches the finer inner terrain to an outer collar roughly 29.7 km across. Missing offshore imagery blends into a constant ocean tint and undefined ocean elevations use sea level. district.py uses 2018 Volusia depth-8 lidar to approximate building outlines, flat roofs and distant canopy heights. Windows, materials and hangar doors are procedural. Data/Lidar/district.json records the source nodes. Use `python regional_data.py district` and `python regional_data.py context` only to restore missing USGS inputs. No network connection is needed at runtime.
- [USGS Volusia Entwine point cloud](https://s3-us-west-2.amazonaws.com/usgs-lidar-public/FL_Peninsular_Volusia_2018/ept.json). Run `python lidar.py 300 11` to restore the local cloud. Class 6 roofs, simplified contours and synthesized facades. MicaPlex coordinates from earlier OSM-based site work, © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), way 711549853. Mast 1.5 m above estimated roof. No field survey.
- [KDAB runway coordinates and elevations](https://www.airnav.com/airport/KDAB). Positions for simulation only. FlightGear-derived aircraft in SourceAssets/Fleet retain their notices. C172P, DA42, DA62 and 737 are visual proxies for variants. Size validation checks envelope extents only. Do not treat liveries or detailed geometry as manufacturer-certified.
- Python with numpy, scipy, OpenCV, Pillow, matplotlib, pyproj, laspy, lazrs, mapbox-earcut and requests. Geospatial wheels are local under .deps. Follow PROGRESS.md for evidence and pending work.
