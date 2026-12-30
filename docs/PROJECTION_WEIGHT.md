# Weighting the two image coordinates

**A fixed reduction in the vertical weight retained 8,728 of 10,176 opportunities to flag a 25 m increase in height.** The corresponding count was 9,581 with the ordinary norm and one with the horizontal component. In the same windows a 25 m forward change triggered 1,403 warnings with the weighted score, compared with 589 for the norm and 1,869 for the horizontal score. All three scores warned on more than 5% of the usable unshifted controls.

[Plan](PROJECTION_WEIGHT_PLAN.md) · [Results](metrics/projection_weight.csv) · [Calculation](../airwatch/projection_weight.py) · [Replay](../airwatch/projection_weight_study.py) · [Tests](../airwatch/test_projection_weight.py)

## One coefficient fixed before replay

We used the scaled horizontal and vertical components x and y of the mean residual. The three scores were the Euclidean norm, |x|, and the norm of (x, 0.6y). The coefficient 0.6 is the ratio of the 3 m horizontal component standard deviation to the 5 m vertical standard deviation in the simulated reports. In a nearly level view, a height error affects mostly the vertical image coordinate. This choice ignores timing uncertainty, range variation and the covariance of optical errors. It has no fitted probability interpretation.

The [previous calibration](PROJECTION_AXIS_CUTOFF.md) used the higher 95th percentile of usable, unchanged reports on the other four aircraft seeds. We applied the same procedure to the weighted score. No shifted cases entered the fits. All 55 recordings repeat motion used in detector development.

## Guarded and shared timing

| Score | Cutoff range | Unshifted warnings / 11,102 | Rate on usable controls | Held seed range |
|---|---:|---:|---:|---:|
| Norm | 5.20–7.11 | 577 | 5.20% | 0–11.60% |
| Horizontal | 2.81–4.12 | 622 | 5.60% | 0–12.65% |
| Weighted | 3.63–4.95 | 641 | 5.77% | 0–13.84% |

The control rates differ on held aircraft. The weighted score introduced 162 unshifted warnings and cleared 98 relative to the norm. Those changes matter when assessing the new warnings with a displaced report.

| Report displacement | Quiet controls with identical reports | Norm | Horizontal | Weighted |
|---|---:|---:|---:|---:|
| 25 m forward | 10,176 | 589 | 1,869 | 1,403 |
| 25 m behind | 10,176 | 533 | 1,731 | 1,305 |
| 25 m right | 10,176 | 9,944 | 10,176 | 10,176 |
| 25 m left | 10,176 | 10,045 | 10,176 | 10,176 |
| 25 m higher | 10,176 | 9,581 | 1 | 8,728 |
| 25 m lower | 10,149 | 9,836 | 0 | 9,105 |

This table uses **all three** quiet controls for each comparison. Seven windows in the [two-score comparison](PROJECTION_HEIGHT.md) warned under the weighted rule before any shift. Requiring simultaneous quiet controls removes those windows. Within the three-way intersection the weighted rule gained 829 forward warnings and lost 15 relative to the norm. For a height increase it gained two and lost 855. These counts describe the same paired observations. The quiet group is defined retrospectively and cannot be selected in the field.

## How much changes on the full schedule?

When each score uses its own quiet controls, new forward warnings increased from 773 with the norm to 1,575 with weighting. This difference is 5.06 percentage points of all 15,840 scheduled windows. Eight passages favored weighting and one tied. Giving the nine passages equal weight gave 6.14 points. Omitting one passage gave 5.32–6.91 points and omitting an aircraft seed gave 4.68–7.84 points. All cutoffs remained fixed during these omissions.

For a height increase the count fell from 9,930 to 9,013, a loss of 5.79 percentage points of scheduled windows. Each passage had fewer new warnings with weighting. With equal passage weights the loss was 3.80 points. Omitting one passage gave losses of 1.32–4.27 points and omitting one seed gave 0.68–4.86 points.

With 100 ms of additional hidden report age, the weighted rule gave 665 control warnings and 1,300 new forward warnings. With Silhouette and shared timing it gave 884 and 77. These totals use each rule's own controls. Choice of optical track, timing and calibration all affect the result. The original fixed norm remains the primary rule. The three-way comparison supplies no operating point at equal realized false-alarm rates.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_weight
python -B -m airwatch.projection_weight_study Results/height.sqlite Results/cutoffs.sqlite Results/weight.sqlite Results/projection_weight.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Replay requires two private archives and new output paths. The local archive stores fold memberships, report masks and calls by rule, offset, history and window with missing code 255. Its parent links preserve the measured residuals. The earlier calibrated norm and horizontal decisions were reproduced exactly. A second calculation used squared scores and direct order statistics. It verified all 30 fits, 1,330,560 scheduled decisions and every field of the 84 aggregate rows.

In the public table, `raw` counts all warnings, `response` counts control warnings or new warnings under each rule, and `common_response` requires all three controls quiet on matching reports. The prefixes `norm` and `horizontal` identify the comparator for paired gains, losses and scheduled percentage point differences. The held ranges concern raw warnings conditional on usable evidence. Undefined percentages are blank.
