# Local runway comparison

This opt-in experiment requires independent grounds for expecting the aircraft above one of the two mapped KDAB runways within a chosen lateral distance. The [off-center stress test](RUNWAY_RESULTS.md) shows why a report used to choose this limit could lead to a misleading conclusion. The example is a known simulated runway departure.

```sh
python -m airwatch.runway_stream --events docs/examples/synthetic_tracks/heavy.jsonl --id A --assume-half-width-m 10 --rule clock
python -m unittest airwatch.test_runway_stream
```

Standard input also accepts mixed [arrival events](REPLAY_CHECK.md). Supply a report ID, a limit in metres (3, 10, 25 or 45) and a rule (`sync`, `clock` or `wide`). The [geometry and allowances](RUNWAY_BOUNDS.md) require a fixed known camera center, calibrated unit ENU directions and compatible ellipsoid heights. Every eligible ray and both runway strips enter the optical hull before the reported position is compared. The ID selects the report stream. No identity is assigned to any image.

For each accepted report the receiver selects its first released exposure with a measurement timestamp at or after the report timestamp. It rejects delays beyond 65 ms. The decision clock includes the arrival queue's 250 ms hold. `optical_m` gives the conditional optical interval at that exposure. `difference_m` gives reported minus optical after all margins, in slant distance and local up. A sign of +1 means farther or higher, −1 nearer or lower, and 0 unresolved. Three consecutive 5 Hz reports with the same nonzero sign are needed for `persistent_sign`. Missing directions at comparison, gaps, an invalid position or a camera change break the streak. A missing or unbounded solution yields no comparison.

## What happened on the shipped heavy-rain example?

A 150 m increase in slant distance begins after seven seconds. The [standard position detector](REPLAY_CHECK.md) stayed silent. The runway comparison under the 12 m, ±250 ms rule evaluated 78 of 80 packets. Two had no direction. A narrower strip can preserve a sign even when other aircraft are in the image. It is also a stronger assumption.

| Half width | Positive decision packets | First receiver time | First conditional difference | Median interval width across 78 packets |
|---|---:|---:|---:|---:|
| 3 m | 19 | 7.72 s | +79 to +280 m | 254 m |
| 10 m | 15 | 7.72 s | +39 to +318 m | 331 m |
| 25 m | 0 | — | — | 494 m |
| 45 m | 0 | — | — | 708 m |

The 10 m result became unresolved again while the offset was still present. On the separate A320neo squall replay the same four limits produced no persistent sign in either channel. These are overlapping decision packets on two previously used synthetic examples. They do not describe independent events. Selecting a narrower width after seeing a response is inappropriate.

## Local video

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.runway_film "$r" "$r/Depth912"
```

The 16-second video `Depth912/KDAB_Runway_Depth.mp4` shows the same DA42 replay with the conditional intervals on a common scale. The gold marker is the injected radial distance change. The teal bar requires three signed comparisons. The gray bar includes zero or has insufficient persistence. The small inset follows the earlier linked image track for display only. Both interval calculations use every eligible measured direction. The original Fast angle-based position check had no sustained indication over this clip. The aircraft's actual bearing still changes during departure.

The builder requires the native archived synthetic camera recording and the corresponding Cadence836 observations. It matches the packet clock, verifies the crop identity against withheld labels, and decodes all 480 output frames at 30 fps. The 1920 × 1080 layout embeds original 1280 × 720 imagery. A timeline, preview sheet and hashes are written alongside the video.
