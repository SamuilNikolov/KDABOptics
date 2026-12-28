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

## Local execution

The controller needs the local source files, two original replay directories and the completed [weather database](WEATHER_LAYOUT.md). Set the deadline to an explicit UTC offset. Use a new destination. The same invocation verifies completed jobs and resumes at the next missing one.

```powershell
$end = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -B -m airwatch.fixed_controls Results/grid.sqlite Results/PixelPair/pair Results/MatchedModels Results/NewWeather/pair Results/WeatherModels Results/CameraControls --until $end
python -B -m unittest airwatch.test_fixed_controls
```

The controller uses psutil to wait for 1 GiB available memory before loading inference libraries and checks for 640 MiB before each subsequent run. It stops on low memory during a run, a 17 GiB disk reserve, a deadline or a `STOP` marker. Repeated `--stop-dir` options add other locations to check. Each exposure sequence must complete before its directory is published locally. Never publish the raw traces or model files.
