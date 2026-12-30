# How much did the simulated reports affect the directional result?

**A +25 m rightward shift introduced 9,426 more warnings than an equal forward shift in the original comparison. Across 64 new sets of simulated target reports the difference ranged from 9,355 to 9,587.** The aircraft trajectories, optical measurements and reference-traffic delay estimates were identical throughout. Only the target report errors, losses and jitter were redrawn.

[Plan](PROJECTION_REPEATS_PLAN.md) · [225 summary rows](metrics/projection_repeats.csv) · [Calculation](../airwatch/projection_repeats.py) · [Archive builder](../airwatch/projection_repeats_study.py) · [Tests](../airwatch/test_projection_repeats.py)

## What the repeat measures

Each repeat used the 55 Guarded recordings of the same nine passages. We generated 96 new twelve-receipt histories per passage. All views and lighting conditions for one passage shared these histories. For each control and each displaced copy, we used identical target errors and losses. We repeated the complete comparison with target positions sampled 100 ms earlier, preserving errors, losses, timing correction and images. The paired differences were calculated within each repeat before summarizing across repeats.

Each window result uses 15,840 scheduled four-report comparisons. The encounter and step rows use 5,280 histories. The original panel is shown separately and contributes nothing to the repeat statistics.

| Shared correction | Original | Repeat mean | Repeat SD | Minimum | Maximum |
|---|---:|---:|---:|---:|---:|
| Usable control windows | 11,102 | 11,164.86 | 30.94 | 11,071 | 11,228 |
| Unshifted window warnings | 756 | 712.03 | 42.51 | 613 | 801 |
| New forward window warnings | 920 | 990.69 | 43.57 | 891 | 1,105 |
| New rightward window warnings | 10,346 | 10,452.83 | 50.71 | 10,335 | 10,579 |
| Rightward minus forward | 9,426 | 9,462.14 | 56.88 | 9,355 | 9,587 |
| New forward encounters with complete evidence | 498 | 538.06 | 30.95 | 461 | 590 |
| New rightward encounters with complete evidence | 2,971 | 3,060.66 | 42.84 | 2,962 | 3,167 |
| Incremental forward step responses by 4 s | 268 | 302.70 | 27.21 | 244 | 383 |
| Incremental rightward step responses by 4 s | 3,375 | 3,452.80 | 30.34 | 3,388 | 3,547 |

The original four-second rightward count lay below all 64 repeats. The matched rightward minus forward difference at that deadline was 3,107 in the original and ranged from 3,070 to 3,226 in the repeats. These observed extremes provide no bound on the next repeat. The control warnings also varied. We retained the original analysis as the primary result.

## Separate target simulation variation from passage weighting

On the scheduled window denominator, the rightward advantage was 59.51 percentage points originally and averaged 59.74 points in the repeats. The **sample standard deviation across repeats was 0.36 points**. The Monte Carlo standard error of the 64-repeat mean was 0.045 points, the sample standard deviation divided by eight. The latter describes the precision of the repeat mean under the fixed simulation assumptions. It would understate the variation of a single run.

Giving each passage equal weight changed the original contrast to 51.41 points. The repeats averaged 51.40 points with a standard deviation of 0.39 points. Thus the choice of weighting changed the summary considerably more than redrawing the target histories. Neither calculation provides a confidence interval for new flights. The [calibration omission analysis](PROJECTION_ANCHORS.md#statistical-interpretation) addresses a different question about reused reference data.

## The additional age did not always change controls in the same direction

Sampling positions 100 ms earlier reduced the forward window count by 222 in the original. The mean paired reduction was 212.56 across repeats, ranging from 162 to 275. In contrast, the original 14 additional control warnings became a mean increase of 3.03 with changes ranging from 24 fewer to 31 more. The simulation consistently reduced new forward warnings across these repeats. It does not support a consistent direction for the change in control count.

## Verification and reproduction

```powershell
python -B -m unittest airwatch.test_projection_repeats
python -B -m airwatch.projection_repeats_study Results/report-projection.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/projection-onset.sqlite Results/projection-repeats.sqlite Results/projection_repeats.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay requires four compatible private archives, fresh output paths and a future UTC cutoff. The archive retains seeds, view and passage links, selected exposures, missing reasons, report masks, rolling decisions, first responses and counts for each repeat. Original histories were checked against the [fixed-window](REPORT_PROJECTION.md) and [onset](PROJECTION_ONSET.md) archives. An independent reconstruction of target errors, exposure choices, direct camera projection, masks and first responses checked 24,710,400 decisions across all schedules, treatments and windows including unavailable outcomes. It verified all 2,700 summary fields.

In the CSV, window support requires matching membership, full support requires all three windows, and each shifted event requires a quiet matched control. The onset rows use the [first-response rule](PROJECTION_ONSET.md). The control rows count the unmodified response. The `right_minus_along` and `late_minus_shared` contrasts are paired, including the difference of the two directional contrasts. The `count` scale is per complete panel. The `pooled_pp` and `equal_pp` scales express scheduled percentages for individual conditions and percentage points for differences. All outcomes retain the scheduled denominator.
