# Keeping up with real rear-view footage

**Two workers completed the 17-scale candidate search within 40 ms on all 3,318 Bucharest measurements.** A single worker missed that budget 1,312 times. Three workers finished within 33.33 ms on every Bucharest measurement. These are search timings on a 480 px wide image. Video decoding, tracking, classification, transmission and display need their own budget.

[Full timing and decision table](metrics/peak_workers.csv) · [Original tracker and review](REAR_PEAKS.md) · [Replay](../airwatch/peak_workers.py) · [Scoring](../airwatch/peak_worker_report.py)

## Timing and repeatability

Each worker owns a subset of the scale tasks for one frame. OpenCV uses one internal thread. Gather results in scale order before applying the same spatial suppression. Warm up once per recording and process all intervening frames in order. The six possible worker-count orders each run once. Recording order alternates within each block. A timing sample covers the scale searches, dispatch, gathering and suppression.

| Recording | Workers | Median (ms) | p95 (ms) | p99 (ms) | Beyond source period | Beyond 33.33 ms |
|---|---:|---:|---:|---:|---:|---:|
| Birmingham | 1 | 30.02 | 33.79 | 36.08 | 0 / 1,656 | 117 |
| Birmingham | 2 | 18.03 | 20.97 | 25.40 | 0 / 1,656 | 4 |
| Birmingham | 3 | 14.31 | 17.23 | 23.36 | 0 / 1,656 | 5 |
| Bucharest | 1 | 39.48 | 46.33 | 50.71 | 1,312 / 3,318 | 3,318 |
| Bucharest | 2 | 22.71 | 25.69 | 27.01 | 0 / 3,318 | 3 |
| Bucharest | 3 | 19.23 | 21.78 | 23.01 | 0 / 3,318 | 0 |

Source periods are approximately 66.73 and 40 ms. Bucharest serial misses ranged from 113 to 542 of 553 in individual blocks. Replaying the measured service costs with a single first-in-first-out queue at clip timestamps would make 1,998 serial Bucharest outputs late. Neither parallel schedule built a backlog beyond one period. Background load and memory pressure varied. These are local replays of two clips and do not establish a guaranteed rate.

## Track decisions and coordinate changes

All 104,454 choices retained their rank and acceptance reason under seven rules. Spatial candidates changed at nine unreviewed Bucharest exposures. Four of those exposures had a changed top location in at least one run. Every changed winner scored 0.20 or less. Against the one-worker search in the same block, the two-worker winner coordinates always matched and three-worker winners differed on three Bucharest measurements. Against the older saved search even the new serial replay had differences. Coordinate equality must be checked separately from rank.

The first attempt stopped on a coordinate mismatch. The complete replay preserved these differences and checked their effect on decisions. Across all repeats there were no changes in the reviewed correct, wrong or withheld labels. The confirmed winner retained 11 correct, two wrong and six withheld on the same 19 scorable sunset frames. These labels measure engine localization. Aircraft type was outside the comparison.

## Reproduce

```powershell
python -B -m airwatch.peak_workers Results/axial.sqlite Results/peaks.sqlite Results/peak-study.sqlite Results/bhx.webm Results/bbu.ogv Results/workers.sqlite --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.peak_worker_report Results/workers.sqlite Results/peaks.sqlite Results/axial.sqlite Results/peak_workers.csv
python -B -m unittest airwatch.test_peak_workers
```

The local version 1 archive stores 14,922 timings in ms, presentation times in seconds, every choice and each coordinate change or score difference above 0.00001. Join to the [candidate archive](REAR_PEAKS.md) by recording, frame and rank. Apply local exceptions by block and worker count. The CSV compares service times with the one-worker run in that block and choices with the older archive. Timing columns repeat across rules. All-block counts include six replays of the same exposures. The original 38 scorable reviews and nine uncertain ones are the complete review set.
