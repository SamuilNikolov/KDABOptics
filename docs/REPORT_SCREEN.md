# What a lower warning count can hide

**None of seven screens corrected an existing false warning on a retained window in the primary moving-camera test.** Screening optical forecast errors reduced 11 false warnings to eight by losing six of the original warnings and adding three on retained observations. That cost 266 of 3,676 usable windows and 237 net correct +25 m detections. Keep the original comparison for now.

[Full counts by method, sky and passage](metrics/report_screen.csv) · [Checks](../airwatch/report_screen.py) · [Replay](../airwatch/report_screen_study.py) · [Source experiment](PIXEL_CLOCK.md)

## Two different failures

These are simulated 1 Hz reports and rendered detector tracks, using the estimated shared 500 ms clock correction. Each passage has 864 scheduled four-report windows across three skies and 96 repeated schedules. Missing windows are separate from missed detections. The number of independent aircraft paths in this table is five.

| Moving Guarded | Available | False at 0 m | Correct +25 m | Correct −25 m |
|---|---:|---:|---:|---:|
| A320neo | 284 | 0 | 203 | 257 |
| B739 | 850 | 11 | 772 | 476 |
| C172P | 855 | 0 | 775 | 821 |
| DA42 | 843 | 0 | 715 | 826 |
| DA62 | 844 | 0 | 673 | 834 |

The A320neo has no usable window in either rain or sunset. It accounts for 580 of the 644 unavailable windows. The B739 accounts for 374 of the 462 missed backward offsets **among available windows**. At sunset alone, 283 of its 284 windows recognized the forward offset and only 76 recognized the backward offset. A single crossing cannot establish a model-wide effect.

## Same comparisons before and after screening

| Moving Guarded | Available | Original false lost with window | False corrected on kept windows | New false | Final false | Correct +25 m |
|---|---:|---:|---:|---:|---:|---:|
| Original | 3,676 | 0 | 0 | 0 | 11 | 3,138 |
| Scatter | 3,255 | 6 | 0 | 5 | 10 | 2,772 |
| Recent position | 3,625 | 0 | 0 | 5 | 16 | 3,092 |
| Forecast | 3,410 | 6 | 0 | 3 | 8 | 2,901 |
| Height | 3,620 | 0 | 0 | 0 | 11 | 3,085 |
| Ground speed | 3,286 | 2 | 0 | 5 | 14 | 2,777 |
| Height and ground speed | 3,209 | 2 | 0 | 4 | 13 | 2,706 |

For the fixed Silhouette pipeline, scatter reduced 129 false warnings to 19. It lost 1,672 windows containing 114 false warnings, corrected three and introduced seven. A lower count by itself gives a misleading impression of improvement. Under an additional hidden 500 ms delay on the moving target, all screens still produced at least 1,521 false warnings. Neither image quality nor height or speed agreement establishes timing.

## Repeat and audit

Use the original [grid fits](GRID_FIT.md) and [clock panels](PIXEL_CLOCK.md). Test both nominal and estimated age at no extra delay, shared correction at 100 ms and 500 ms additional age, and mandatory extra readings at 500 ms. No target labels, horizontal residuals or injected shifts enter the screens.

* For each valid report both fit endpoints must pass the selected [image consistency test](FIT_QUALITY.md) at 5 m. Compare scatter, recent position, forecast and the joint scatter and recent check. Missing features fail the corresponding check.
* Independently compare the absolute report minus optical differences in height and ground speed to 10 m and 3 m/s, separately and together. These diagnostic cutoffs are exploratory. In a real investigation, inconsistent height or speed can themselves be meaningful.
* Recompute the original mean residual and scoring direction with the retained reports. Require at least two of four. Each CSV event total after filtering equals its original count minus `_dropped` (lost window) minus `_off` (changed decision) plus `_on` (new decision). For the false column, off means corrected. For signed hits, off means a missed discrepancy. Totals, passage groups and weather splits overlap.

```powershell
python -B -m airwatch.report_screen_study Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/report-screen.sqlite Results/report_screen.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_report_screen
```

The v1 local store links each of 625 panels to its parent take, scenario and arm. Decode `flags` with [unpack](../airwatch/turn_study.py) as (96, 12) uint8. Metadata maps bit values to rejected checks. Start from the parent's report code 0 and retain reports with no policy bits set. Unavailable reports have zero flags and remain unavailable. A separate scalar pass checked all 304,103 available report masks against the source endpoints and simulated measurements. All 1,640 aggregate rows balance against the reference decisions. These experiments do not change the live tower.
