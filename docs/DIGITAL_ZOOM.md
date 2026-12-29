# When one camera zooms during a pass

The [recovery experiment](ZOOM_RECOVERY.md) separates registration from second-eye ID loss and tests a fixed-axis image estimator.

**During a 1.25× hold the estimator recovered 504 of 600 positions with exact zoom metadata. Image registration recovered one.** Even after the lens returned to the original scale, neither image registration nor an unchanged focal setting produced a supported position. The result applies to a specific detector, stereo tracker and digital resampling experiment. The next check needs to separate camera calibration errors from failure to reacquire a lost track.

[Position and type](metrics/zoom_optical.csv) · [1 Hz comparisons](metrics/zoom_radio.csv) · [Processing times](metrics/zoom_service.csv) · [Fixed-camera controls](FIXED_CONTROLS.md) · [Next viewing angles](ASPECT_SURVEY.md)

## What changed

Replay five simulated passes (DA42, DA62, C172P, B739 and A320neo) in cold-front rain, high noon and sunset. The 15 stereo recordings reuse the same five paths. Each has 480 planned 1280 × 720 exposures over 16 s. There are 31 missing stereo frames across the set. Keep the first camera's Guarded 811 detections identical in all conditions. Rerun the second detector from scratch in rotating condition order.

Zoom the second image about the calibrated principal point using bilinear sampling **before** detection. Stay at 1× for 3 s, increase smoothly to 1.25× by 6 s, hold until 10 s, then reverse the ramp by 13 s. The final three seconds reuse the original scale. Resampling existing Unreal pixels adds no optical detail. Native focal changes during rendering remain a separate experiment.

* `trim` uses the archived unzoomed control. All conditions use the central 75% of the second sensor in each dimension and a four-pixel anchor margin.
* `reported` rectifies with the exact scale at each exposure, an idealized metadata channel.
* `blind` uses the original calibrated frame, estimates image motion at 10 Hz and predicts between updates. It has no access to the injected scale.
* `stale` keeps the initial calibration throughout the zoom.

The optical selector designates the first qualifying moving track once and never switches. Only the audit uses the simulated flight to check support and score estimates. Use the original anchor without the later 4 m correction. Recompute the fixed control's labels, errors and 1 Hz decisions against the archived audit, with absolute numeric tolerance 0.000001.

## Availability first

Score positions at 10 Hz from 1.5 to 14.5 s inclusive. The after column covers only this schedule's final 1.5 s including both endpoints. A position can have no type vote.

| Condition | Positions / 1,965 | Hold / 600 | After / 240 | Correct / wrong type | Usable 1 Hz histories / 3,840 |
|---|---:|---:|---:|---:|---:|
| Fixed | 1,600 | 519 | 197 | 1,143 / 26 | 2,888 |
| Exact scale | 1,537 | 504 | 181 | 1,073 / 76 | 2,648 |
| Image registration | 358 | 1 | 0 | 218 / 22 | 0 |
| Stale calibration | 207 | 0 | 0 | 129 / 15 | 0 |

Only 195 positions survived all four conditions, all before the hold. Image registration supplied 1,345 of 1,350 possible detector inputs over the last three seconds. This rules out a complete absence of registered images as the explanation for the lack of late estimates. A supplied image can still have a poor transform. The selector's one-time designation also makes loss of identity expensive.

Sunset accounted for 61 of the 63 positions lost under exact metadata, all on the C172P pass. The sunset B739 had 124 supported positions in both conditions. Its 87 correct and 25 wrong type votes became zero correct and 75 wrong. This one pass accounted for 75 of the 76 errors under exact metadata. Correlated votes on one aircraft should never count as independent classification trials.

## Accuracy on the same observations

On 1,537 matched positions, exact metadata versus fixed gave mean absolute errors of 3.392 versus 3.301 m along the runway, 0.306 versus 0.294 m vertically and 1.391 versus 1.376 m/s in projected speed. The main change was availability.

Use the same 256 nominal 1 Hz timing histories per recording and require early and late optical support. Compare interval midpoints on 2,648 common histories. Exact metadata yielded 3.825 m mean absolute displacement error versus 3.785 m fixed. Neither produced a directional false call on the zero-shift controls. At the 20 m threshold the negative and positive 25 m injections gave 1,450 and 2,497 correct directions with metadata versus 1,474 and 2,471 fixed. No four-way comparison is possible. An empty set of usable histories gives no evidence of low false alarm rates.

## Compute cost and local data

On available frames, median and 95th percentile processing took 13.17 and 19.73 ms for exact metadata, 15.76 and 31.85 ms for image registration and 13.75 and 20.43 ms with stale calibration. The image method rejected 2,962 exposures and exceeded 33.33 ms on 147 of its 4,207 available frames. These times cover second-eye preparation and detection only. They exclude decoding, artificial zoom, the first camera, association, failed registration intervals and rendering. The fixed trace has no comparable timing. End-to-end tower throughput remains unmeasured here.

Use the original recordings and [full fixed control grid](FIXED_CONTROLS.md). Supply a future UTC deadline, a fresh output directory and one numerical thread. The aggregate checker needs no private recordings.

```powershell
python -B -m airwatch.digital_zoom Results/fixed Results/Original/pair Results/NewWeather/pair Results/zoom --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.zoom_audit Results/fixed Results/controls.sqlite Results/zoom Results/zoom.sqlite
python -B -m airwatch.zoom_summary Results/zoom.sqlite Results
python -B -m airwatch.check_zoom
python -B -m unittest airwatch.test_digital_zoom
```

The local version 1 database keeps source, implementation, model and trace digests, parent seeds, source groups, settings, nominal slots, missing outcomes, timings and optical support. Join the 7,860 `optical` rows by source digest and tick across methods, and the 15,360 `radio` rows by source digest and draw. Positions and velocities use local east, north and up in metres and m/s. Time is in seconds. Repeated draws share the same camera track.

The tables' `own` fields use all supported observations for a condition. Optical `paired` and `baseline` use its intersection with the fixed control. The `shared` fields require all four conditions. A blank error has no denominator. Sky, configuration and phase summarize the same observations. Do not sum across groupings.
