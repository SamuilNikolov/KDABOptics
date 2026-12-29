# Transferring clock calibration to rendered aircraft detections

**Using a timing correction from other aircraft cut false warnings from 1,773 to 11 on 3,676 matched four-report windows.** It recovered 3,138 forward +25 m discrepancies where the uncorrected comparison recovered one. All 11 remaining false warnings came from the same simulated B739 crossing, ten at sunset and one at midday.

The targets are now [image-derived optical tracks](MOTION_VECTORS.md) from the KDAB testbed. The donor calibration still uses [analytical stereo observations](LAG_POOL.md) on separate turns. The injected common offset is 500 ms for both. This tests whether transfer can work on imperfect target imagery. The availability of a reliable common offset on a real receiver is an open question.

[All weather and model comparisons](metrics/pixel_clock.csv) · [Packet and optical matching](../airwatch/pixel_clock.py) · [Replay](../airwatch/pixel_clock_study.py) · [Paired scoring](../airwatch/pixel_clock_report.py)

## Unreported latency still matters

The rotating and zooming Guarded test has 4,320 scheduled windows, including missing outcomes. Each of five underlying aircraft passages is rendered in three skies. Each recording has 96 simulated timing and measurement schedules with three non-overlapping four-report windows per schedule. The following table uses each method's own available windows.

| Additional age | Timing supplied | Available | False at 0 m | Correct +25 m | Correct −25 m | Horizontal MAE at 0 m |
|---|---|---:|---:|---:|---:|---:|
| None | None | 3,687 | 1,777 | 1 | 3,687 | 21.19 m |
| None | Other aircraft | 3,676 | 11 | 3,138 | 3,214 | 4.85 m |
| None | Known nominal age | 3,673 | 2 | 3,450 | 3,240 | 4.20 m |
| 100 ms | Other aircraft | 3,676 | 9 | 2,013 | 3,514 | 6.25 m |
| 100 ms | Also use extra age when supplied | 3,676 | 8 | 2,686 | 3,351 | 5.26 m |
| 500 ms | Other aircraft | 3,676 | 1,913 | 1 | 3,676 | 21.73 m |
| 500 ms | Also use extra age when supplied | 3,657 | 353 | 1,165 | 3,547 | 10.56 m |
| 500 ms | Require extra age | 2,356 | 14 | 1,989 | 2,055 | 5.07 m |

Requiring a separate reading under 500 ms of additional age cost 1,325 windows of earlier support and gained five. On the 2,351 common windows, false warnings fell from 1,187 to 14 and forward detections increased from one to 1,984. The extra reading is simulated, available with 60% probability and accurate within 50 ms by construction. The negative-direction counts can look strong when stale positions already make an undisplaced aircraft appear behind.

## Image quality and model differences

At the common 500 ms offset with no additional delay, applying the donor correction yielded these moving-view results. The height and horizontal speed columns measure how far the window-averaged optical and reported values disagree. They include simulated feed errors. See the [optical-only scores](MOTION_VECTORS.md) for errors against the true path.

| Weather | Available / 1,440 | False | Correct +25 m | Horizontal | Height | Ground speed |
|---|---:|---:|---:|---:|---:|---:|
| Cold-front rain | 1,135 | 0 | 961 | 4.16 m | 3.18 m | 0.81 m/s |
| Midday | 1,417 | 1 | 1,125 | 5.01 m | 3.22 m | 1.18 m/s |
| Sunset | 1,124 | 10 | 1,052 | 5.36 m | 3.19 m | 0.92 m/s |

On 3,391 windows shared with the fixed Guarded pipeline the moving pipeline produced 11 false warnings versus 15 and 2,929 forward detections versus 2,938. Across the larger 55-recording fixed panel, Guarded supported 10,323 of 15,840 windows and Silhouette 5,345. On 5,240 shared windows Guarded produced seven false alarms versus 91 and 4,370 forward detections versus 4,759. Silhouette returned no usable rain windows and just 62 at sunset. Missing difficult observations severely limits conditional comparisons.

## Independent measurements and limits

The trajectories come from the [10 Hz slot-based fit](GRID_FIT.md) with the capped image reference correction. The detector and trajectory fit are frozen before sampling any reports. A known nominal association between target and feed is assumed for this sensitivity analysis. Each target aircraft is excluded from both donor turn segments. The held-out correction is fixed before observing target positions. Repeated camera configurations on the same aircraft passage share the simulated radio schedule.

The 12 nominal receipt epochs span seconds 3–14. The simulated feed samples its trajectory at nominal time minus the true common and extra ages plus ±50 ms uniform jitter. Packet loss is 15%. Gaussian position noise is 3 m per horizontal axis and 5 m vertically, with one-second correlation 0.9⁵. Ground speed has independent 1 m/s Gaussian error. The known-age comparison still includes jitter. Compare with linearly interpolated optical position and velocity at the estimated report epoch. An optical state missing at a required interpolation endpoint makes the comparison unavailable. This replay does not test when the detector finishes.

Use at least two measurements in a four-report window. The horizontal norm of the mean residual triggers at 20 m. The forward and backward tests add a signed 25 m offset along the simulated instantaneous horizontal trajectory, leaving velocity unchanged. A hit must point into the correct half-plane. The vertical and speed discrepancies use the absolute mean signed difference within each window. Detection does not imply a cause. Repeated timing draws and weather variants are dependent.

## Repeat and audit

```powershell
python -B -m airwatch.pixel_clock_study Results/grid-fit.sqlite Results/vectors.sqlite Results/lag-pool.sqlite Results/turn.sqlite Results/pixel-clock.sqlite Results/pixel_clock.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_pixel_clock
```

The v1 local store links 125 takes, nine underlying passages, donor IDs, seeds, clock values and 1,875 measurement panels to hashed source databases. Use the [turn decoder](../airwatch/turn_study.py). Unless specified, arrays are compressed float64. Shared corrections have 96 entries, packet arrays use (96,12), and report and noise vectors add four values in east, north, up and ground speed order. Direction adds two values. Codes are uint8 and distinguish loss, missing age, outside-grid and optical failures. Window residuals and directions have 288 rows in draw then window order. The CSV compares each method with the donor correction on the same take. Additional fixed Guarded reference rows compare the same source images across rigs or models. Pairing is by window and can include differences in usable packets within it.
