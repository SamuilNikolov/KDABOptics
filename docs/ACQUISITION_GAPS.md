# Where the A320neo track disappeared

**In rain the cameras kept seeing the aircraft after the second tracker changed its identifier. At sunset the second camera often lacked a nearby detection to pair.** These failures occurred in both the fixed control and the rotating, zooming replay.

[All 30 conditions](metrics/acquisition_gaps.csv) · [Candidate extraction](../airwatch/acquisition.py) · [Audit](../airwatch/acquisition_study.py) · [Missing comparisons](REPORT_SCREEN.md)

## Exposures after the original designation

The system designated the same A320neo approach at slot 66 in all six conditions. Each row covers 414 exposures at 30 Hz from that slot on. All have images, successful registration, the target center on both sensors and a nearby detection on the original first-eye track.

| Sky | Second view | Original pair | Compatible alternative track | Both nearby but pairing failed | No nearby second detection |
|---|---|---:|---:|---:|---:|
| Cold-front rain | Rotating and zooming | 34 | 296 | 43 | 41 |
| Cold-front rain | Fixed | 36 | 297 | 53 | 28 |
| Midday | Rotating and zooming | 410 | 0 | 4 | 0 |
| Midday | Fixed | 414 | 0 | 0 | 0 |
| Sunset | Rotating and zooming | 7 | 79 | 8 | 320 |
| Sunset | Fixed | 8 | 90 | 3 | 313 |

In the moving rainy replay the last original pair appeared at slot 102. A single replacement supplied 296 compatible observations from slot 139 onward. At sunset, the 79 later candidates were fragmented across five second-eye tracks. The other four simulated passages supplied no compatible alternatives to their initial second-eye designation after acquisition in either camera condition.

## Consequences for 3D measurements

Across 131 scheduled estimates on the moving rainy take, seven preceded designation, 100 lacked the minimum of 24 recent pairs, 17 failed other fit checks and seven returned a state. The sunset counts were seven, 109, 11 and four. At midday all 124 estimates after designation succeeded.

The [earlier recovery experiment](PROJECTIVE_REPLAY.md) had ten opportunities to replace the rainy second track with a fitted alternative. Extrapolating the last estimated motion rejected all ten. Unconditional replacement raised seven supported estimates to 54. At sunset no replacement passed the original proposal requirements. These results motivate checking image continuity and recovered accuracy separately.

## How the attribution works

Replay the frozen detector traces and recover the original designation. Compare each observation on its first-camera track with all simultaneous second-camera detections. Record a candidate only when a unique pair passes the original ray intersection and apparent-width checks. Keep competing identifiers, missing inputs, undetected slots and the original fit outcomes. All published stereo pairs and supported state slots must match the parent archive.

Only after this step, project the simulated target and other aircraft into each calibrated image. Check nominal field limits and the applied second-camera pixel warp. A nearby candidate must be closest to the intended aircraft and within the larger of 8 pixels or half its measured width. This checks proximity and framing. It cannot establish that the anchor is unbiased.

The moving condition uses similarity registration. Its fixed control is the matched trim replay, distinct from the registered fixed baseline in [the clock study](PIXEL_CLOCK.md). This analysis preserves the original fit timing and uncapped optical anchors. Exposure counts begin at designation and include slots beyond the last 10 Hz fit. Fit counts cover the full scheduled grid. Repeated exposures, skies and views share the same five flight paths.

## Repeat and verify

```powershell
python -B -m airwatch.acquisition_study Results/projective.sqlite Results/fixed/manifest.json Results/rotation/manifest.json Results/acquisition.sqlite Results/acquisition_gaps.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_acquisition
```

Keep the original job directories beside their manifests. Each trace must match its fingerprint. The v1 store separates observations in `frames` from label-based `scoring`. Join on take and slot. Coordinates are east, north and up in meters. Missing candidates are null. Peer reservations are finalized after slot 180 and must only be used after that time. Labels, seeds, source digests, modes, camera settings and fit outcomes are linked through `takes` and the parent archive. A separate audit reconciled all 14,400 slots, 3,930 fit histories and the 30 summary rows. No live association rule changed.
