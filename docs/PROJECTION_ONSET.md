# How quickly did the camera flag a changing report?

**Four seconds after a 25 m rightward step, 3,375 of 5,280 histories had a new warning ahead of the matched control. Only 268 did so for a forward step.** For a six-second ramp to the same displacement, the corresponding counts were 1,041 and 56. This is a second analysis of the [same simulated camera A recordings](REPORT_PROJECTION.md), with an initially unshifted interval.

[Protocol specified before transient replay](PROJECTION_ONSET_PLAN.md) · [272 aggregate groups](metrics/projection_onset.csv) · [Scoring](../airwatch/projection_onset.py) · [Archive builder](../airwatch/projection_onset_study.py) · [supplementary onset plot](PAPER_EVIDENCE.md#supplementary-plot-of-onset)

## Count the histories that never got a fair comparison

We evaluated the first four scheduled 1 Hz reports as a baseline. Each second thereafter, we compared up to four recent reports with the visual track, requiring at least two usable pairs including the newest. A first post-onset warning counts as **incremental** if the unshifted control had not warned through that decision and the same reports contributed to both scores at that decision. The comparison with a control is available only in the experiment. A real observer sees only the raw warning.

Of the 5,280 Guarded histories with shared timing and the fixed threshold, 1,512 lacked a usable baseline and 245 already had a warning. Of 3,523 initially quiet histories, two never had a supported update. At +25 m, 2,828 had support at the final decision. Gaps in between were possible. All 5,280 remain in the denominator below. In the unchanged control, **427** of the 3,523 quiet starts generated a warning over eight seconds (12.1%). This is a different endpoint from the 6.8% unshifted warning fraction per usable, nonoverlapping window.

| Offset | Raw warnings by 8 s | Incremental by 4 s | Incremental by 8 s | Median time if incremental | Median injected offset then |
|---|---:|---:|---:|---:|---:|
| Right step | 3,519 | 3,375 | 3,439 (65.1%) | 2 s | 25 m |
| Forward step | 888 | 268 | 636 (12.0%) | 5 s | 25 m |
| Right ramp | 3,415 | 1,041 | 3,234 (61.3%) | 5 s | 18.78 m |
| Forward ramp | 745 | 56 | 415 (7.9%) | 7 s | 25 m |

Each final offset is +25 m relative to the instantaneous course. The raw counts include 80, 252, 181 and 330 cases respectively in which the matched control warned first or at the same time. No first warnings in these four groups were excluded for different packet masks. The 18.78 m describes the injected shift at the triggering measurement. The score does not estimate range or recover displacement in metres. Medians exclude histories without an incremental warning. For example, the forward step reached only 12.0% of scheduled histories after eight seconds, so the median time across all scheduled histories was never reached.

A [common timing offset](PROJECTION_ONSET_INTERVAL.md) changed which histories met the four-second deadline. Of the 268 incremental forward step responses, 197 persisted throughout −125 to +25 ms. Of those 197, 28 changed their first warning time.

The [analytical onset comparison](VIEW_ONSET.md) repeats this timing rule on ten other paths with exact image points. It separates the effect of viewpoint from optical track acquisition.

The [change from the opening window](PROJECTION_CHANGE.md) produced the same four-second forward count of 268 with only 112 histories in common. Unchanged reports generated 691 warnings by eight seconds with that rule.

The [confirmation study](PROJECTION_CONFIRM.md) required two warnings a second apart. It reduced unshifted responses by eight seconds from 427 to 214, with losses of 226 incremental forward and 40 incremental rightward step responses.

## What changes the result?

* Giving the nine passages equal weight reduced the rightward step response at eight seconds from 65.1% to 58.1% and increased the forward response from 12.0% to 14.0%. Five simulated aircraft seeds underlie the nine passages. The 96 schedules per recording measure variation in report delivery and error. They do not provide independent flights.
* The forward step gave 645 incremental warnings with the nominal age known, 636 with the independently estimated shared delay, 490 with an extra hidden 100 ms and 154 with receipt time alone. The quiet baselines also changed. These totals describe the full pipeline under each clock.
* Using the [other-seed 99th-percentile cutoff](PROJECTION_THRESHOLDS.md) left 94 pre-existing warnings, with no new warnings in the 3,674 initially quiet controls under shared timing. It yielded 1,382 incremental rightward step alerts and 868 rightward ramp alerts. Neither forward treatment produced an incremental alert at +25 m.
* At +60 m rightward, the final decision had support in only 1,957 quiet-start histories for either shape. An early warning can precede loss of the projected point. Absence of later evidence cannot clear a discrepancy.

The simulator changes reported position at the jittered measurement time. The evaluator timestamps a warning at report receipt. These times omit camera delivery, inference and display delays. This analysis describes a discrepancy under specific geometry, timing and noise assumptions. It cannot establish spoofing, jamming or operational response time.

## Reproduce and inspect

```powershell
python -B -m unittest airwatch.test_projection_onset airwatch.test_projection_onset_figure
python -B -m airwatch.projection_onset_study Results/report-projection.sqlite Results/projection-thresholds-checked.sqlite Results/pixel-clock.sqlite Results/projection-onset.sqlite Results/projection_onset.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay requires the original private archives, compatible source versions, a fresh destination and a future UTC cutoff. The public figure uses only the aggregate CSV. The archive stores view and passage links, cutoffs, nine rolling scores and four-bit inclusion masks per history, per-report visibility, first decisions and last supported times. A zero first time means no qualifying raw onset warning. A zero last time indicates no supported post-onset check. The signed injection at the first warning is missing when there was no warning.

The first seven count columns beginning with `no_baseline` partition each row. `quiet_at_end` means at least one supported follow-up without a warning observed by the horizon, even if the last supported check was earlier. `followed_to_end` requires support at eight seconds. `warned_1s` through `warned_8s` and their incremental counterparts count cumulative histories. The `balanced` series reports fractions after averaging the nine passage-specific fractions. The study cross-checked disjoint windows against the original archive. An independent pass verified all 1,436,160 paired rule decisions and every aggregate field against the saved scores, masks and measurement times.
