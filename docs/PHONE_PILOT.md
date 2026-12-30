# MicaPlex phone pilot · field checklist

Use the [rooftop validation protocol](ROOFTOP_VALIDATION.md) to decide which measurements can support a field claim. The first visit is for equipment and timing checks. Reserve later, independent sessions for evaluation.

## Minimum recording for an initial overlay

Use one rigidly mounted camera. Record the optical center's latitude, longitude and height with its vertical datum. Measure true heading, pitch and roll, then check the alignment against independent fixed landmarks distributed across the image. Record lens calibration, resolution, orientation, distortion, zoom and effective crop for that exact video mode. Keep the view fixed and avoid electronic stabilization that changes the image mapping. If the camera moves, record time-aligned poses instead.

Keep each original frame timestamp and the mapping to UTC, including a clock check at the beginning and end. Retain time uncertainty. For the overlapping ADS-B archive, preserve the time of the last position update separately from message contact, API time and local receipt. Identify altitude type and units. A barometric altitude cannot be used directly as an ellipsoidal height. See the [OpenSky timestamp definitions](https://openskynetwork.github.io/opensky-api/rest.html), [camera projection](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) and [fisheye model](https://docs.opencv.org/4.x/db/d58/group__calib3d__fisheye.html).

First compare the projected report with a manually marked aircraft in a clear, isolated pass. Log pixel and angular residuals before enabling automated associations. Compare timing sensitivity separately. At 60 m/s a 0.5 s uncertainty corresponds to 30 m along track, with image displacement depending on geometry. Use separate passes for alignment and evaluation. An aircraft used to set the clock or aim cannot independently verify those parameters on the same pass. A single image gives a bearing. Use independent range information to evaluate absolute 3D position or a separate reference to establish the cause of a discrepancy.

After extracting calibrated bearings, use the [offline timing audit](IMAGE_SESSION.md) to check which reported measurements can be paired with camera exposures. Keep separate logs for exposure, measurement, publication and delivery.

If a separate state timestamp is available, record its source and arrival for the [clock comparison](WITNESS_AUDIT.md). Leave the witness absent if the provider cannot supply one. Never substitute a phone receipt time for a position measurement time.

Research plan, 22 December 2026. The existing results are synthetic. The first field visit should answer whether the equipment resolves useful outlines, maintains alignment and preserves time. A phone can collect useful images before it qualifies as a calibrated instrument.

## 1 · Test the optics before buying a rig

- [ ] Borrow one phone with a physical telephoto camera. Use a rigid mount at an approved observation point. If available, add a second fixed wide view for context. Keep the original recordings locally.
- [ ] Confirm the physical lens stays selected for the full recording. Check low light, focus changes, thermal throttling and the saved field of view. Record the actual video mode, stabilization, digital crop, orientation, exposure and focus settings. Try 4K30 and 1080p30 on the same scene.
- [ ] Use a distant static target of known width and range to estimate image scale near the center. Verify actual resolved detail and contrast on the original frames. A digital crop can enlarge a blur.
- [ ] Measure the apparent span in pixels at the intended aircraft distances. Select a closer segment or stronger optical magnification if aircraft remain small. Verify the test aircraft types actually use that segment.
- [ ] Record a continuous 20-minute clip. Count unique exposures, time gaps, blur, camera drift and temperature-related changes. Verify the target stays inside the view long enough to build track history.
- [ ] Compare sensor readout time at each resolution and frame rate if the device reports it. Track static features near the top, middle and bottom during vibration. Save an unstabilized reference where available. In the [synthetic vibration comparison](WEATHER_RESEARCH.md#rolling-readout-during-vibration), the 24 ms scan left 3.29 px residual motion at p95 across five image locations and nearly doubled primary misses compared with an instantaneous scan. Check the actual phone before choosing a mode.

The [experimental row correction](WEATHER_RESEARCH.md#correcting-row-dependent-motion) reduced the simulated residual from 3.29 to 0.44 px and recovered 127 missed primary detections with a known 24 ms scan. It slightly worsened primary bearing p95. Keep the originals, record the physical scan direction relative to the saved image and check several different recording starts against independent landmarks.

### Planning geometry

The [simulation camera](../airwatch/micaplex_8deg.json) is near 29.18364° N, 81.04348° W, approximately 28.38 m MSL including an assumed 6 m mast. Its nominal center looks toward 254.29° true at +0.13° elevation. The [local runway model](../sitegeo.py) places the midpoint of 07L/25R about 1.97 km away at 253.49° true and the midpoint of 07R/25L about 1.07 km away at 233.33°. These are initial aiming estimates. One fixed 8° horizontal view cannot center both. Check actual obstructions and mount coordinates on site.

For a centered, unforeshortened 13.55 m DA42 span on an ideal rectilinear lens, use `pixels = width_px × 13.55 / (2 × range_m × tan(horizontal_FOV / 2))`. Substitute 14.60 m for the simulated DA62. Range is line of sight. At 1080p with the same field, halve the 4K widths. Actual angle, rain, focus and processing change the useful detail.

| Horizontal field | DA42 at 1 km, UHD | DA42 at 2 km, UHD | DA42 at 2 km, 1280-wide search |
|---|---:|---:|---:|
| 65° | 41 px | 20 px | 7 px |
| 20° | 148 px | 74 px | 25 px |
| 15° | 198 px | 99 px | 33 px |
| 10° | 297 px | 149 px | 50 px |
| 8° | 372 px | 186 px | 62 px |

The current detail reader accepts rectilinear views up to 22°. The default type gate requires a detected width of 60 pixels. With `--reference-gates` that threshold is expressed at 1280-wide scale, equivalent to 180 native pixels at 3840. Width alone cannot guarantee identification. Preserve native regions around detections for a separate experiment. Treat the wide view as a search or review aid.

### First lens comparison at the rooftop

Try one fixed telephoto view near 233.33° true for the simulated trainer passes. Start with the closest available physical lens to a 10° horizontal field and compare with a wider 14–15° view if available. Record the measured field after any stabilization crop. A second telephoto view near 253.49° covers the other simulated runway segment. An additional wide camera is useful for context. Check the runway actually in use before aiming.

In the [fixed-view projection study](WEATHER_RESEARCH.md#fixed-micaplex-camera-layouts), the nominal 10° pair placed all 2,133 simulated Diamond exposures above 180 px at UHD. A −2° yaw shift lost 433 complete outlines. At 14° the pair kept every Diamond in frame through both yaw shifts but only 1,024 reached 180 px at nominal aim. Check actual sharpness and tracking on a borrowed device before buying equipment.

## 2 · Calibrate the installed camera

- [ ] Record a static reference before and after each pass. Measure residual landmark motion with stabilization off and on, including the corners. Keep both clips and calibrate the crop for each setting. The [vibration replay](WEATHER_RESEARCH.md#camera-vibration-and-stabilization) showed that a few pixels of camera movement can disrupt the detector even if the aircraft remains in frame.
- [ ] Save original full frames and a camera log. Include phone and physical lens IDs, mode, native dimensions, actual output crop, frame presentation times, exposure times with clock source, exposure duration, focus, gain, zoom, rolling shutter information where available and all changes during the session.
- [ ] Measure the optical center and its displacement from the surveyed reference, including height datum. Record phone position and uncertainty, gravity and compass as initial estimates. Check true versus magnetic north and phone body versus optical axis.
- [ ] Calibrate focal lengths, principal point and distortion using target images across the frame in the recording mode. Rectify to a fixed pinhole image with square pixels and known crop before replay. The current pinhole reader uses a single focal length. A phone distortion vector cannot be copied into the simulator's fisheye parameters.
- [ ] Estimate pointing from known stationary landmarks distributed across the image and in elevation. Reserve other landmarks for independent validation. Save pixel and angular residuals by location at the beginning and end. Repeat after remounting. Invalidate a calibration if the camera moves or changes crop, lens or stabilization.
- [ ] Estimate clock offset and drift independently at both ends of the session using a timed visual event referenced to a common clock. Account for frame readout and exposure duration. Keep raw timestamps, conversion parameters and uncertainty. Do not fit timing or pointing from the flight reports being evaluated.
- [ ] Budget the errors per pass. For example, 1 m transverse at 2 km is about 0.029°. At 70 m/s across the view, a 50 ms time error adds about 0.10°. The same speed along the sightline has much less angular effect. Reject comparisons where the estimated errors could explain the discrepancy.

Apple exposes [per-frame intrinsics on supported configurations](https://developer.apple.com/documentation/avfoundation/avcaptureconnection/iscameraintrinsicmatrixdeliverysupported) and a [heading uncertainty](https://developer.apple.com/documentation/corelocation/clheading/headingaccuracy). Android [Camera2 capture metadata](https://developer.android.com/reference/android/hardware/camera2/CaptureResult#SENSOR_TIMESTAMP) describes exposure timing and the clock source. Check what the selected phone and recorder actually preserve. A stock video file alone may be sufficient for visual trials.

### How calibration can hide a resolution benefit

In the [paired synthetic sensitivity study](WEATHER_RESEARCH.md#calibration-sensitivity-on-the-same-exposures), a 0.05° pitch error raised the Full HD 95th-percentile bearing error from 0.0226° to 0.0588–0.0612°. A 1% error in calibrated focal length raised it to 0.0344–0.0405°. The experiment reinterprets measured pixels under alternate calibrations. Actual phone performance still needs measurement. Check landmarks near the center and both edges before and after each recording, especially if the physical lens or video crop changes.

### Fit the pointing direction and check independent landmarks

The local `airwatch.landmarks` command estimates forward, right and up directions for one stationary rectified camera. Supply a surveyed optical center, calibrated pixel focal length and known stationary landmarks. It uses no aircraft observations or flight reports. The tool assumes a rectified pinhole lens with square pixels, landscape orientation and at most 22° horizontal field. It cannot correct an inaccurate mount survey, optical distortion, changing image crop or a moving camera.

1. Measure each landmark in the rectified video. Pixel centers start at (0, 0) in the top left. Use the camera and landmark positions in the same local east, north and up coordinates in metres as [sitegeo.py](../sitegeo.py). The local up coordinate differs from elevation above sea level.
2. Prepare a CSV following the [synthetic example](examples/synthetic_landmarks.csv). Assign at least three noncollinear points to `fit` and reserve separate points for `check` before calibration. Spread points over the view and include several independent checks in practice. Each ID, position and image point must be unique.
3. Supply the width, height, focal length and local optical center. The default principal point is the frame center. For an off-center rectified image, use `--principal X Y` with coordinates in the actual video. The command accounts for the internal square sensor crop.
4. Inspect `residuals.json` before using the resulting `field.json` with the video reader. Pixel vectors are predicted minus measured. The angular statistics include every point, while pixel RMSE excludes projections outside the aperture. Investigate any outside point, unexplained error or drift. The tool gives a candidate calibration and has no automatic pass threshold.

This example uses generated coordinates for a software check only. The last check point was displaced two pixels to the right.

```sh
python -m airwatch.landmarks docs/examples/synthetic_landmarks.csv Results/Recognition/weather/LandmarkExample811 --eye 1416.29117115 413.61331189 17.80937818 --size 1280 720 --focal-px 9152.42578125
```

Expected independent results are 1.414 px RMSE and a maximum angular residual near 0.01249°. The four fit points have effectively zero error. Use a fresh output directory each time and replace all example inputs before testing physical hardware.

### How much does a camera survey matter?

In the [simulated calibration check](metrics/field_sensitivity_811.csv), assuming the camera was 3 m higher than the actual virtual mount pushed 557 of 2,114 measured bearings above the current experimental 0.16° comparison threshold. A 3 m underestimate pushed 552 above it. An accurately registered camera had zero such samples. This happened with unchanged aircraft trajectories and visual detections. Measure lens height relative to the surveyed reference, include the mount offset and reconcile the vertical datum before interpreting discrepancies.

Run `python -m airwatch.field_sensitivity Field811` on the saved SustainHD811 and SustainLand811 results. This offline calculation uses the four stock-paint Full HD Diamond passes in simulated heavy rain. It reads saved optical rays and checks each unperturbed angular error against the independent trajectory. The reference never changes the detections or labels. The first and last three exposures of each clip are excluded from every case to support both directions of time shift. Of 2,136 interior exposures, 22 missed localization and 114 of the remaining 2,114 had a bearing with no published type.

| Assumed change, one at a time | Range of p95 angular error across passes | Samples above 0.16° |
|---|---:|---:|
| None | 0.0135–0.0326° | 0 |
| Reference position 100 ms later | 0.0357–0.0935° | 0 |
| Camera yaw 0.1° clockwise | 0.1091–0.1311° | 0 |
| Camera 3 m north | 0.1299–0.1762° | 88 |
| Camera 1 m higher | 0.0559–0.0799° | 0 |
| Camera 3 m higher | 0.1626–0.2196° | 557 |

The time experiment interpolates the simulated ENU trajectory between adjacent observations. The direction and speed of each pass affect the result. A small clock bias can even partially cancel an existing bearing error. Use an independent timing reference in the field. These are single-frame exceedances on correlated trajectories. Operational false-alarm rates would require testing association, consecutive measurements and independent real flights. No phone accuracy was measured.

## 3 · Replay with the correct timebase

If the device provides exposure times on a separate local clock, use the [independent timing mark workflow](EXPOSURE_CLOCK.md) to check the mapping before replay. Preserve the original times and the mapping diagnostics.

The local reader supports a file with one measured time per decoded frame in display order. A separate capture or conversion tool must supply this CSV. No phone application is included. Use a single clock in seconds for exposures and the later reports. The following times are illustrative.

```csv
frame,exposure_s
0,100.010
1,100.040
2,100.110
```

```sh
python -m airwatch.run --source rectified.mov --calibration field.json --exposures exposures.csv --output optical.jsonl
```

- [ ] Follow the [calibration convention](RECOGNITION.md#live-inputs). Use the actual field calibration. For a centered active-height crop, store the rectified principal y coordinate plus half the width minus half the height. Use local east, north, up coordinates in metres and orthonormal forward, right, up axes.
- [ ] Frame indices must start at zero and advance by one. Preserve time gaps for missing exposures. A mismatch in length raises an error at the end of a full replay or at the first missing row. Discard partial output on failure. Run without a frame limit to verify length. A matching count alone cannot prove synchronization.
- [ ] Keep the independent optical output and configuration before comparing reports. This command uses the packaged baseline. Record explicit model paths, options and versions for experimental candidates. Check a second replay with reports for identical visual estimates.
- [ ] Inspect false tracks and missed passes manually, including intervals with no aircraft. Verify a sample of individual frames against the measured clock. An arrival timestamp or nominal video rate alone is insufficient for measuring report discrepancies.

## 4 · First data collection and evaluation

- [ ] Start with 10–20 daytime passes for feasibility plus empty intervals, birds, traffic, occlusions and types outside the model set. Seek independently documented DA42 and DA62 passes. Use an unresolved twin label when independent subtype evidence is unavailable. This sample is for diagnosing failures.
- [ ] Split by day, physical aircraft and flight before any adaptation. Keep the final test group sealed. Sample clear, overcast and wet conditions separately. Annotate rain on the lens separately from rain in the scene. Include changes of paint, distance, view angle and illumination. Treat night as a separate study.
- [ ] Compare motion detection and tracking, shape-only classification, appearance controls, pretrained transfer and local fine-tuning on identical held-out flights. Compare against a simple geometric baseline. Allow unknown types and abstention. Report misses, wrong subtype, coverage, time to first stable answer, track swaps, false tracks per hour and p50/p95 bearing error. Use flight-level uncertainty.
- [ ] Test the entire capture, transport, decode, inference and output path on Windows and Apple Silicon. Measure sustained throughput, tail latency, dropped frames, memory and heat. A 30 fps throughput goal and a latency target are separate requirements.
- [ ] Validate report clocks, altitude references and quality independently. The comparator expects WGS84 ellipsoid height in metres. Keep pressure altitude separate. Confirm clean association before measuring residuals. Record ambiguous and stale data explicitly.
- [ ] Begin with angular residuals. Test known offsets in saved report copies only. Estimate false alarms on clean flights before interpreting injected differences. A discrepancy may reflect clock, calibration, association or feed errors. It cannot establish intent.
- [ ] For independent depth, add a second surveyed and synchronized viewpoint with enough parallax, or an independently instrumented cooperative aircraft. Evaluate altitude, range and speed against separate reference measurements. Test a runway constraint only on verified centerline segments and report those results separately.

### Check assumptions before using runway alignment

In the [simulated 07R alignment test](WEATHER_RESEARCH.md#sensitivity-to-camera-and-runway-alignment), shifting the assumed line sideways by just 2 m raised horizontal p95 error from 3.1 m to 13.9–15.1 m. A pointing error of ±0.05° in yaw gave 9.2–10.3 m. A ±0.05° pitch error raised vertical p95 from 0.27 m to about 1.38 m. These figures apply to the simulated MicaPlex geometry. Use the measured uncertainties from the installed phone when budgeting field error.

During scouting, preserve bearing-only results for every pass. Keep [single-camera size estimates](WEATHER_RESEARCH.md#position-and-orientation-from-a-single-detail-camera) and [runway-constrained speeds](WEATHER_RESEARCH.md#speed-and-vertical-rate-on-saved-tracks) in separate columns. Mark segments with independently verified alignment before scoring. A position calculated by assuming an aircraft lies on a runway cannot establish that it stayed on that runway.

## Readiness decisions

| Decision | Evidence required |
|---|---|
| Record a scouting session | Stable view and original video available |
| Score real bearing | Held-out landmark checks, measured clock and calibration error budget |
| Score aircraft type | Independent labels, usable pixel sizes, unknown aircraft and flight-level holdout |
| Compare live reports | Verified time and height references, measured nominal residuals and association reliability |
| Claim metric 3D performance | Independent position reference, observable geometry and repeatability across flights |

[Recognition methods](RECOGNITION.md) · [Synthetic development results](WEATHER_RESEARCH.md) · [Camera controls](../HYBRID.md)
