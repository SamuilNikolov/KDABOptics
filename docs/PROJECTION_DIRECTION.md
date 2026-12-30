# One camera offset throughout a recording

**A common image shift preserved at least 420 of 920 original forward responses. Only 208 of the 920 persisted for every direction.** Individual windows changed at different angles. In the most unfavorable combination of directions for the total, 456 windows responded, including newly introduced events. All three counts use the same nominal exposure times.

[Fixed analysis](PROJECTION_DIRECTION_PLAN.md) · [Aggregate data](metrics/projection_direction.csv) · [Circle calculation](../airwatch/projection_direction.py) · [Replay](../airwatch/projection_direction_study.py) · [Tests](../airwatch/test_projection_direction.py)

## How an offset can hide a warning or create one

We used the [original simulated recordings](REPORT_PROJECTION.md) and 1 Hz report histories. Each comparison uses a signed two-dimensional mean, projected report minus measured anchor, multiplied by $1000/f$ for focal length $f$ in pixels. A translation of length one in these units corresponds to 8.13–14.66 pixels in the images. We added the same translation to all residuals in one recording, including the control. We kept optical association, visibility and packet membership fixed.

For an unshifted report the event is a warning. For a displaced report the event is a **new warning**, requiring a quiet control and a warning with the displacement on the same reports. Each event can persist, disappear or first arise after translation. For example, translating the residuals one unit to image right throughout the panel preserved 490 of 920 forward events and introduced 256, giving 746. Translating to image left preserved 757 and introduced 628, giving 1,385. The corresponding unshifted counts were 822 and 834. The effect on the forward comparison would be difficult to infer from those two control counts alone.

## Guarded with shared timing

Each row includes all 15,840 scheduled windows, with 11,102 usable. The four central columns apply a single direction across all recordings. The final column allows a different direction in each of 55 recordings. Directions refer to the residual in the image. Report displacements refer to the aircraft's course.

| Report position | No translation | Right | Down | Left | Up | Range across recording offsets |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged | 756 | 822 | 869 | 834 | 837 | 707–984 |
| 25 m ahead | 920 | 746 | 1,018 | 1,385 | 963 | 456–1,724 |
| 25 m behind | 809 | 1,230 | 795 | 531 | 840 | 365–1,442 |
| 25 m right | 10,346 | 10,255 | 10,233 | 10,268 | 10,265 | 10,104–10,395 |
| 25 m left | 10,346 | 10,280 | 10,233 | 10,268 | 10,265 | 10,118–10,395 |

Giving each of nine passages equal weight, the lower and upper forward counts correspond to 3.52% and 12.59% of scheduled windows. Omitting one passage at a time gave 2.57–3.96% for the lower endpoint and 10.80–14.06% for the upper. Repeated schedules sample report errors and loss on the same optical track. The ranges measure sensitivity to the chosen recordings.

At 25 m forward, the number of original events retained ranged from 420 to 839. The number introduced ranged from 22 to 931. Adding their separate minima gives 442, which could not be attained as a total. Optimizing each row also permits different directions. No single set of offsets need attain the endpoints of two rows simultaneously.

## Calculation and scope

For a mean residual $v$ of length $r$ at angle $\phi$, translate by $(\cos\theta,\sin\theta)$. Its squared length becomes

$$
r^2+1+2r\cos(\theta-\phi).
$$

A warning occurs at 25 or above on this squared scale. For $4\le r\le6$ we solve the equality for all crossing directions. We combine crossings from both conditions and all windows in a recording, include the four cardinal directions and evaluate each boundary and one point between successive boundaries. Equality warns, so a control on the boundary cannot contribute a new warning. Each endpoint is the sum of its separate recording extrema.

The [previous calculation](PROJECTION_ALIGNMENT.md) asked which individual events persist throughout the disk. Its count of 208 matches the intersection over the circle at fixed exposure. The lower total of 456 here applies only to translations of length exactly one, with exposure times fixed. Interior lengths were not optimized. Neither result assigns probabilities to offsets or estimates rooftop calibration accuracy. A uniform translation cannot represent lens distortion or movement of the camera.

## Reproduction

The first command checks the public table and numerical boundary cases. The replay requires the private original projection archive and fresh outputs.

```powershell
python -B -m unittest airwatch.test_projection_direction
python -B -m airwatch.projection_direction_study Results/report-projection.sqlite Results/direction.sqlite Results/projection_direction.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The CSV contains the three counts for each report condition, profile and timing setting. The equal-weight and omission columns use all scheduled windows within each passage. The private archive links to the original packet masks, observations and histories. It retains the eligibility mask and all tested angles and counts per recording, including 300 of 1,100 sweeps with no usable windows. Angles alternate between boundaries and interior points in radians from image right toward image down.

An independent line–circle intersection calculation checked all 127,824 boundary and interval evaluations, using a different point in each open interval. It reproduced every count, all 60 aggregate rows and the earlier individual persistence counts. No rendered image, detector or threshold changed.
