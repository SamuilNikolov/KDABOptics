# Horizontal and vertical image residuals

**Using only the horizontal coordinate reduced unshifted warnings from 756 to 216 and left all 11,102 usable windows warning for a 25 m rightward shift.** The extra 540 new rightward warnings came entirely from quieter controls. For a 25 m forward shift, new warnings instead fell from 920 to 614. These counts use Guarded, shared correction for age, measured optical points and the same cutoff of five.

[Analysis plan](PROJECTION_AXES_PLAN.md) · [Aggregate data](metrics/projection_axes.csv) · [Calculation](../airwatch/projection_axes.py) · [Replay](../airwatch/projection_axes_study.py) · [Tests](../airwatch/test_projection_axes.py)

## What the camera measures

Each rule uses the same [signed mean residual](REPORT_PROJECTION.md) in the image. Let its scaled components be $x$ to the right and $y$ down. The scores are $\sqrt{x^2+y^2}$, $|x|$ and $|y|$. The displacement direction refers to the aircraft's course. An image coordinate does not measure East, North or altitude in isolation.

We kept all 15,840 scheduled windows. The following comparisons share 11,102 usable windows on identical packets. The unshifted row counts raw warnings. Other rows count new warnings with a quiet control under each respective rule.

| Report position | Two coordinates | Horizontal | Vertical |
|---|---:|---:|---:|
| Unchanged | 756 | 216 | 435 |
| 25 m ahead | 920 | 614 | 50 |
| 25 m behind | 809 | 519 | 21 |
| 25 m right | 10,346 | 10,886 | 4 |
| 25 m left | 10,346 | 10,886 | 6 |

Among the 756 unshifted warnings, 204 met the horizontal cutoff alone, 423 the vertical cutoff alone and 12 both cutoffs. The other 117 required the two components together. With the simulated reference anchor, the corresponding counts were 23, 416, five and 113. With the [projected report noise term](PROJECTION_TERMS.md) in isolation, the counts were 20, 408, seven and 102. The experiment imposed position errors with standard deviations of 3 m in each horizontal world direction and 5 m vertically. The results are conditional on that assumption and these camera poses.

## Why can a smaller score give more new warnings?

A component's magnitude cannot exceed the vector norm. A shifted window that fails the original threshold therefore cannot begin warning when we discard a coordinate. A control that originally warned can, however, become quiet. This opens a new opportunity for a warning after displacement.

With a 25 m rightward shift both rules warned on all 10,346 windows whose controls were quiet under both rules. With a 25 m forward shift the original norm warned on 920 of the same windows and the horizontal score on 512. Dropping the vertical coordinate lost 408 responses in this subset, or 3.94 percentage points. Another 102 windows qualified only because their controls became quiet. The net loss was 306.

Giving each of the nine underlying passages equal weight, the horizontal score reduced unshifted warnings by 3.88 percentage points of scheduled windows. Omitting one passage gave reductions of 3.27–4.34 points. The change in new rightward warnings was equal and opposite. New forward warnings fell by 2.25 points with equal passage weights, by 1.91–2.52 after omitting a passage and by 1.51–2.74 after omitting an aircraft seed. Each passage had fewer new forward warnings.

These comparisons hold the threshold fixed. They give no evidence that one score would perform better at an equal false-warning rate. All nine simulated passages share motion with detector development. The primary two-coordinate rule is unchanged.

The [paired ranking comparison](PROJECTION_RANK.md) removes the fixed cutoff. It asks how often a shifted score exceeds an unshifted one from another schedule in the same recording and time block.

## Reproduction

The first command checks the public data. The replay requires compatible private archives and fresh outputs.

```powershell
python -B -m unittest airwatch.test_projection_axes
python -B -m airwatch.projection_axes_study Results/anchors.sqlite Results/terms.sqlite Results/axes.sqlite Results/projection_axes.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The aggregate table distinguishes measured anchors, simulated reference anchors and the report noise term alone. Raw totals use all usable windows for the indicated treatment. A matched comparison requires identical usable packet masks. The four axis categories partition raw norm warnings. Gains and losses compare the indicated endpoint to the two-coordinate rule. The common columns restrict shifted comparisons to controls quiet under both rules. Rates and omissions use the scheduled denominator unless marked usable or common.

The private archive links to signed residuals, observations, packet histories and seed assignments. It stores the original masks and three warning bits in order of norm, horizontal and vertical, with 255 denoting unavailable. An independent calculation using squared coordinates verified 1,393,920 scheduled component comparisons including missing outcomes and reproduced every field in all 264 rows.
