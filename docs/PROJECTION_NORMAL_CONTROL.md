# Why excluding control warnings can make the distance estimate look more accurate

For a 25 m forward shift, the transverse measurement was within 5 m of the report discrepancy at **1,002 of 1,098 first warnings**. Keeping only warnings that preceded any observed warning in the control left **620 of 620** within tolerance. The restriction removed all 96 large errors and 382 measurements that were within tolerance. The camera, estimate and warning times were unchanged.

[Exploratory plan](PROJECTION_NORMAL_CONTROL_PLAN.md) · [Joint counts](metrics/projection_normal_control.csv) · [Public calculation](../airwatch/projection_normal_control.py) · [Archive replay](../airwatch/projection_normal_reference_study.py) · [Checks](../airwatch/test_projection_normal_control.py)

## Which warnings remain?

Each shift used 5,280 replays of 55 recordings from nine simulated development passages. Each recording reused the 96 report histories of its passage. We held the selected track, reports used, exposures and age correction fixed between the control and the shifted copy. Every estimate uses the original observations through the first warning on the displaced stream. A control enters only after that estimate has been made.

In each direction 1,441 replays lacked a usable window. Quiet replays had a usable window and no displaced warning. The next four columns give the timing of the first observed control warning relative to the first displaced warning. The last column counts gaps before a displaced warning that preceded any observed control warning.

| Shift | Quiet | Earlier | Same | Later | Absent | Warned | Gaps |
|---|---:|---:|---:|---:|---:|---:|---:|
| Forward | 2,741 | 8 | 470 | 93 | 527 | 1,098 | 14 |
| Right | 0 | 0 | 250 | 352 | 3,237 | 3,839 | 66 |

* **All** includes every displaced first warning.
* **Before** includes Later and Absent. A missing earlier comparison is allowed.
* **Observed** further requires every control window through the decision to be usable and quiet.

A warning in a subsequent control window has no effect on either restriction. Although a paired replay supplies both histories, a live observer cannot know what would have happened in the unshifted stream.

## Measuring the transverse report discrepancy

This [target](PROJECTION_NORMAL_REFERENCE.md) includes the original position error at each report epoch. All distances refer to the component across the mean camera bearing. The scheduled percentage counts replays with a retained first warning and a measurement within 5 m, divided by 5,280. Discarded counts only measurements within 5 m excluded relative to All.

| Shift | Sample | Warnings | Within 5 m | Above 25 m | Within per warning (%) | Within per replay (%) | Discarded |
|---|---|---:|---:|---:|---:|---:|---:|
| Forward | All | 1,098 | 1,002 | 96 | 91.26 | 18.98 | 0 |
| Forward | Before | 620 | 620 | 0 | 100.00 | 11.74 | 382 |
| Forward | Observed | 606 | 606 | 0 | 100.00 | 11.48 | 396 |
| Right | All | 3,839 | 3,743 | 96 | 97.50 | 70.89 | 0 |
| Right | Before | 3,589 | 3,589 | 0 | 100.00 | 67.97 | 154 |
| Right | Observed | 3,523 | 3,523 | 0 | 100.00 | 66.72 | 220 |

We expected the large errors to disappear. The [earlier analysis](PROJECTION_VECTOR_OVERLAP.md) and [paired replay](PROJECTION_NORMAL_REFERENCE.md) traced all 96 to the same recording with simultaneous first warnings. The 96 histories reuse the same imagery. The restricted result gives no basis for predicting a perfect success rate on new flights.

## Recovering the imposed shift

Here the target excludes the original position error. The estimated distances and membership of each sample remain unchanged. After the first restriction, 18 forward and 150 rightward measurements still missed this target by more than 5 m. No miss exceeded 25 m in either restricted sample.

| Shift | Sample | Warnings | Within 5 m | Above 25 m | Within per warning (%) | Within per replay (%) | Discarded |
|---|---|---:|---:|---:|---:|---:|---:|
| Forward | All | 1,098 | 966 | 96 | 87.98 | 18.30 | 0 |
| Forward | Before | 620 | 602 | 0 | 97.10 | 11.40 | 364 |
| Forward | Observed | 606 | 588 | 0 | 97.03 | 11.14 | 378 |
| Right | All | 3,839 | 3,574 | 96 | 93.10 | 67.69 | 0 |
| Right | Before | 3,589 | 3,439 | 0 | 95.82 | 65.13 | 135 |
| Right | Observed | 3,523 | 3,374 | 0 | 95.77 | 63.90 | 200 |

## Effect on the scheduled comparison

The scheduled fraction can only stay constant or decrease when the original measurements are retained and some warnings are excluded. Its change in percentage points is $-100D/N$, where $D$ is the discarded count and $N$ the number of scheduled replays. The range recomputes both counts after omitting each passage in turn. These ranges describe the nine passages. All changes use unrounded fractions.

| Shift | Target | Sample | Change (points) | Omission range (points) |
|---|---|---|---:|---:|
| Forward | Shift | Before | −6.89 | −8.29 to −5.60 |
| Forward | Shift | Observed | −7.16 | −8.61 to −5.90 |
| Forward | Report | Before | −7.23 | −8.70 to −5.85 |
| Forward | Report | Observed | −7.50 | −9.03 to −6.15 |
| Right | Shift | Before | −2.56 | −3.12 to −1.77 |
| Right | Shift | Observed | −3.79 | −4.40 to −3.12 |
| Right | Report | Before | −2.92 | −3.56 to −2.10 |
| Right | Report | Observed | −4.17 | −4.86 to −3.48 |

## Reproduction

    python -B -S -m airwatch.projection_normal_control
    python -B -S -m unittest airwatch.test_projection_normal_control

The 321 joint frequency rows include warnings only. The first column uses the anonymous passage order in the [paired errors](metrics/projection_normal_reference.csv). First denotes the cutoff in seconds, order the control timing and prefix the availability of earlier windows. A full prefix can include an earlier control warning. The two signed error codes retain the original thresholds. Zero is exact. Magnitudes 1 through 4 denote (0, 5], (5, 10], (10, 25] and above 25 m.

The public calculation reconciles the order and gaps with the [window histories](metrics/projection_vector_schedule.csv) and the paired errors with their frequencies by passage and cutoff. Those margins alone do not identify their joint distribution. Reconstructing the pairing requires the six archives described in the [reference comparison](PROJECTION_NORMAL_REFERENCE.md#reproduction).

    python -B -m airwatch.projection_normal_reference_study PATH_TO_ARCHIVES

A second calculation formed angular distances from the recorded bearings, used unshifted positions less noise at the report epochs, and evaluated the squared image residuals. It reproduced every joint count across 4,937 displaced first warnings. No field observations entered this calculation.
