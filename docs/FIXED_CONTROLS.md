# Camera B controls

The [per-eye vote comparison](VIEW_VOTES.md) found a large gap between the two recognition streams. The aim is to separate what changes when B is cropped from what changes when its image is also moved and registered.

Use all 55 KDAB camera and weather combinations and the frozen Guarded weights. Reuse the archived registered run. For each input, run two additional passes in alternating order. Start with the two backlit twin views, selected after seeing their previous errors. Order the remainder by the stable configuration and weather digest. Treat all results as developmental.

| Condition | View A | View B |
|---|---|---|
| Fixed | Full fixed image | Full fixed image |
| Trim | Full fixed image | Fixed central region, nominal warp and edge check |
| Registered | Full fixed image | Simulated change in pan, tilt, roll and zoom, background alignment, central region and edge check |

The trim pass uses the same rectification path and visibility check as registration with the nominal geometry. The registered comparison combines the effects of motion, resampling, registration failures and changes in the tracker after missing images. None of the three conditions changes the camera baseline or the actual physical sightline.

The [controller](../airwatch/fixed_controls.py) checks original inputs, model and implementation fingerprints, camera descriptions, exposure slots and output digests. It records how many per-frame detection lists from camera A differ from their archived counterparts. Inspect any differences before attributing changes to B. Preserve missing estimates when aggregating supported positions, type votes and paired 1 Hz decisions. Pair by the original input digest and tick or draw. Acquisition dates, processing times and alternative treatments never count as extra independent passages.

## All 55 paired recordings

**With the fixed central crop in B, Guarded supplied 532 positions at 660 scheduled checks. The moving, registered stream supplied 438.** All 438 were retained at those times. At the denser 10 Hz schedule the fixed crop added 922 positions and lost eight relative to the registered stream.

[Availability and matched errors](metrics/camera_controls.csv) · [Paired gains and losses](metrics/camera_effects.csv)

| Camera B | Positions / 660 | Correct labels | Wrong labels | Shared position MAE along runway | Height MAE | Speed MAE |
|---|---:|---:|---:|---:|---:|---:|
| Registered | 438 | 271 | 27 | 3.63 m | 0.335 m | 1.65 m/s |
| Trim | 532 | 351 | 21 | 3.41 m | 0.307 m | 1.60 m/s |
| Fixed | 505 | 334 | 25 | 3.27 m | 0.314 m | 1.68 m/s |

Position counts and label counts use each condition's own support. The three error columns use the same 425 supported checks. The full fixed view had the lowest along-runway error on this subset, while the cropped view returned more positions. There are nine simulated passages. This comparison uses the existing development imagery.

All 110 new replays preserved every raw detection list from camera A. Of 26,247 synchronized exposures, B supplied 24,834 registered images and all 26,247 images in each fixed treatment. A's **selected** vote changed on 23 of the 4,534 shared 10 Hz positions between registered and trim. A current pair and its identity are chosen jointly, even with unchanged raw detections.

### What happened to the Diamond mistakes?

Across the four backlit Diamond recordings, all conditions shared 488 supported positions at 10 Hz. The registered stream had 148 swaps. Both fixed conditions had 69. Of the 79 swaps removed, **nine became correct labels and 70 became abstentions**. Neither fixed treatment introduced new swaps on this subset. The two fixed variants gave identical combined decisions here. On the separate primary schedule swaps fell from 15 to seven. This supports testing a fixed view for type recognition, while leaving a substantial unresolved DA62 problem.

### Does it improve 1 Hz comparisons?

| Camera B | Usable / 14,080 | False at zero | Correct −40 m | Correct +40 m |
|---|---:|---:|---:|---:|
| Registered | 7,812 | 0 | 7,750 | 7,812 |
| Trim | 8,941 | 0 | 8,613 | 8,941 |
| Fixed | 8,938 | 0 | 8,610 | 8,938 |

Trim added 1,162 usable histories and lost 33. It returned more correct backward calls overall. Its unresolved backward cases rose from 62 to 328. Higher coverage can expose additional difficult views. The [directional study](DIRECTIONAL_ERROR.md) diagnoses the bias on the registered baseline. Each column reuses 256 histories per recording and assumes the earlier bounded camera and report timing model. No deployment default changed.

## Exploratory backlight pilot

The [first two recordings](metrics/camera_pilot.csv) each supplied 124 of 131 scheduled positions on exactly the same ticks in all three conditions. Camera A's detection lists were identical across the four new runs. Here are the combined label decisions on those 124 positions per recording at 10 Hz. Fixed and trim yielded identical counts.

| Aircraft | View B | Correct | Wrong | Abstained | Mean absolute along-track error |
|---|---|---:|---:|---:|---:|
| DA42 | Registered | 83 | 30 | 11 | 1.17 m |
| DA42 | Fixed or trim | 102 | 0 | 22 | 1.24 m |
| DA62 | Registered | 35 | 80 | 9 | 0.93 m |
| DA62 | Fixed or trim | 43 | 69 | 12 | 0.97 m |

Keeping B fixed eliminated the incorrect combined calls on this DA42 pass. The DA62 still had 69 errors and camera A issued no type votes on its supported positions. A change to image handling alone would leave a substantial problem. These two recordings were selected for their errors and cannot establish a general improvement.

Each condition correctly signed both 40 m shifts on 227 of 256 DA42 draws and 231 of 256 DA62 draws, with zero false directions on their usable unshifted histories. The remaining draws were unusable. Each draw reuses the passage and shares the timing schedule across conditions.

## Local execution

The controller needs the local source files, two original replay directories and the completed [weather database](WEATHER_LAYOUT.md). Set the deadline to an explicit UTC offset. Use a new destination. The same invocation verifies completed jobs and resumes at the next missing one.

```powershell
$end = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -B -m airwatch.fixed_controls Results/grid.sqlite Results/PixelPair/pair Results/MatchedModels Results/NewWeather/pair Results/WeatherModels Results/CameraControls --until $end
python -B -m unittest airwatch.test_fixed_controls
python -B -m airwatch.control_audit Results/grid.sqlite Results/MatchedModels Results/WeatherModels Results/CameraControls Results/camera-pilot.sqlite --pilot
python -B -m airwatch.control_report Results/camera-pilot.sqlite Results/camera_pilot.csv
python -B -m unittest airwatch.test_control_audit
```

For the full grid, score the full database using the same audit and report commands with the pilot flag removed. Also run the paired comparisons and validate the public results.

```powershell
python -B -m airwatch.camera_effects Results/camera-controls.sqlite Results/camera_effects.csv
python -B -m airwatch.check_camera_controls
```

Choose new database and CSV names after all 110 jobs finish. The audit recomputes the original registered estimates and 1 Hz decisions against the archived weather grid before accepting the controls. Local SQLite views `optical` and `radio` pair treatments by source digest and tick or draw respectively. Retain missing and unsupported outcomes. Timestamps are in seconds, aspects in degrees, position errors in meters and projected speed errors in m/s.

In the report, `own` scores each condition on its supported positions. `matched` takes the three-way intersection within each recording. The primary schedule samples whole seconds 3 through 14. The all schedule uses 10 Hz from 1.5 through 14.5 seconds. Omitted votes count as abstentions on supported positions. Frame and 1 Hz decision counts repeat across both schedules. Groupings overlap, so never sum the entire file.

The controller uses psutil to wait for 1 GiB available memory before loading inference libraries and checks for 640 MiB before each subsequent run. It stops on low memory during a run, a 17 GiB disk reserve, a deadline or a `STOP` marker. Repeated `--stop-dir` options add other locations to check. Each exposure sequence must complete before its directory is published locally. Never publish the raw traces or model files.
