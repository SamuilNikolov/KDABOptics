# Separating calibration from the choice of image coordinate

**Calibrating the horizontal score on other aircraft increased the number of new 25 m forward warnings from 773 to 2,052 relative to the similarly calibrated norm.** Unshifted warnings rose from 577 to 622. Both rules exceeded 5% on the held controls. A threshold of five applied to both scores had given the opposite ordering for forward displacements.

[Comparison specified before fitting](PROJECTION_AXIS_CUTOFF_PLAN.md) · [Results](metrics/projection_axis_cutoff.csv) · [Calculation](../airwatch/projection_axis_cutoff.py) · [Replay](../airwatch/projection_axis_cutoff_study.py) · [Tests](../airwatch/test_projection_axis_cutoff.py)

## Why the comparison changes

The [fixed cutoff](PROJECTION_AXES.md) gave 920 new forward warnings using the norm and 614 using the horizontal component. Dropping the vertical component can only reduce the magnitude of the score. A [comparison of orderings](PROJECTION_RANK.md) suggested that the horizontal coordinate could nevertheless separate displaced histories from controls.

For each of five simulated aircraft seeds we set aside every recording of that seed. We fitted the 95th percentile of each score using the same usable unshifted measurements of the remaining four seeds, separately for each optical profile. The score was the norm of the mean residual or the magnitude of one component, scaled by 1,000 divided by focal length in pixels. All calibration used the shared estimate of report age. We indexed the sorted scores from zero and rounded the product of the percentile fraction and one less than the sample size upward. Scores equal to the selected value warned.

## Guarded with shared timing

Each row uses the same 11,102 usable windows of 15,840 scheduled. The four displacement columns count new warnings. They require a quiet unshifted comparison with the same contributing packets under the rule in that row. The original two-coordinate rule at five remains the primary result of the paper.

| Score at training percentile 95 | Cutoff range | Unshifted | 25 m ahead | 25 m behind | 25 m right | 25 m left |
|---|---:|---:|---:|---:|---:|---:|
| Norm | 5.20–7.11 | 577 | 773 | 678 | 10,293 | 10,394 |
| Horizontal | 2.81–4.12 | 622 | 2,052 | 1,899 | 10,480 | 10,480 |
| Vertical | 4.15–5.48 | 620 | 56 | 37 | 10 | 6 |

The norm and horizontal scores warned in 5.20% and 5.60% of usable controls. Only 280 warnings coincided. Switching from the norm to the horizontal score cleared 297 and introduced 342. The unshifted fractions ranged from zero to 11.60% across the five held seeds with the norm and from zero to 12.65% with the horizontal component. The training fractions were within 0.02 percentage points of 5% in both cases.

The forward shift produced 1,321 raw warnings with the norm and 2,491 with the horizontal score. It cleared 29 and 183 of the respective unshifted warnings. Of the 773 new warnings with the norm, 556 remained new with the horizontal score. The latter lost 217 and gained 1,496.

| Control status | New with norm | New with horizontal | Difference |
|---|---:|---:|---:|
| Both quiet, 10,183 windows | 592 | 1,872 | +1,280 |
| Only norm quiet, 342 windows | 181 | 0 | −181 |
| Only horizontal quiet, 297 windows | 0 | 180 | +180 |

Within the common quiet group, 1,316 windows gained and 36 lost a forward warning. In the two groups where only one control was quiet, all 361 changes involved displaced reports that warned under both rules. The 1,279 net additional responses therefore came almost entirely from different decisions on displaced positions with a common quiet baseline.

For new forward responses, the horizontal advantage was 8.07 percentage points of scheduled windows. Eight passages favored the horizontal score and one tied. The mean difference across passages was 9.76 points. Leaving one passage out gave 8.62–10.98 points and leaving one aircraft seed out gave 7.77–12.41 points. These ranges hold the fitted thresholds fixed and describe the evaluation mix. They exclude refitting uncertainty.

## What limits this result?

| Time assignment | Usable | Norm control | Horizontal control | Norm new forward | Horizontal new forward |
|---|---:|---:|---:|---:|---:|
| Correct nominal age | 11,086 | 576 | 588 | 775 | 2,072 |
| Shared estimate | 11,102 | 577 | 622 | 773 | 2,052 |
| Additional 100 ms of age | 11,102 | 592 | 649 | 603 | 1,693 |
| Receipt time | 11,112 | 936 | 1,756 | 157 | 588 |

All rows use the frozen 95th percentile thresholds and a 25 m forward shift. Timing conditions can change which windows qualify. With receipt time alone the horizontal rule gave 878 raw forward warnings, fewer than the 1,756 warnings without a shift. Counting just the 588 new warnings would obscure the loss of earlier warnings.

At the 99th percentile with shared timing, each rule warned in 189 usable controls. The norm produced one new forward warning and the horizontal score produced 48. The [calibration audit](PROJECTION_REFIT.md) shows how a single recording affected the upper tail of the norm. Changing the optical profile also mattered. At the 95th percentile, Silhouette gave 55 and 89 new forward warnings with the norm and horizontal component, respectively, and 905 and 872 controls warned.

This experiment estimates responses to horizontal displacements on repeated simulated approaches. It does not compare the scores at equal realized false-alarm rates or establish that a horizontal score can detect an altitude error. All recordings share motion with detector development. The threshold comparison leaves out an aircraft during calibration only.

## Verification

```powershell
python -B -m unittest airwatch.test_projection_axis_cutoff
python -B -m airwatch.projection_axis_cutoff_study Results/anchors.sqlite Results/axes.sqlite Results/projection-thresholds-checked.sqlite Results/cutoffs.sqlite Results/projection_axis_cutoff.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay requires three private archives and fresh output paths. It reproduces calibration membership, cutoffs and decisions of the [earlier 99th percentile norm](PROJECTION_THRESHOLDS.md) for all five offsets. An independent check used the original report archive, direct order statistics, explicit membership and a separate calculation of omission ranges. All 60 fits, 3,801,600 scheduled decisions including missing entries and 240 aggregate rows agreed.

The private decision records store report masks by displacement, history and window and call codes by score and those same axes. Missing scores use code 255. The parent records supply the original coordinates and paired report histories. In the public data, `response` counts raw warnings for controls and new warnings for shifts. Gain and loss columns compare each score to the norm. The suffix `control` records changes outside the common quiet set. The subset ending in `control_only` requires both scores to warn after displacement. The suffix `common` requires two quiet controls. Held extrema refer to raw warnings on usable windows of each seed. Percentages use the 0–100 scale and columns ending in `pp` use percentage points. Undefined contrasts are blank.
