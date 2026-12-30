# How often does the measured aircraft position change the warning?

**Of 756 warnings without a displacement, 523 persisted at the simulated reference point.** This result concerns the [original recordings](REPORT_PROJECTION.md), with the Guarded profile, the shared timing estimate and the fixed threshold. Replacing the optical point cannot correct a late or noisy report. Nor can this diagnostic recover an aircraft the tracker missed.

[Analysis plan](PROJECTION_ANCHORS_PLAN.md) · [All 120 comparisons](metrics/projection_anchors.csv) · [Sensitivity to omission](metrics/projection_omissions.csv) · [LaTeX manuscript](../paper/main.tex)

## The same 11,102 usable control windows

| Measured decision | Reference quiet | Reference warned | Total |
|---|---:|---:|---:|
| Quiet | 10,312 | 34 | 10,346 |
| Warned | 233 | 523 | 756 |
| Total | 10,545 | 557 | 11,102 |

The original rule selected an image track before any report comparison. For the diagnostic we then replaced each contributing image point with the projection of the intended aircraft origin at the same exposure time. The substitution uses linear interpolation of a 10 Hz simulator reference. It changes neither the chosen exposure nor the mask of included reports. The other 4,738 scheduled windows remain unavailable.

The reference point removed 233 warnings and introduced 34, a net reduction of 199. Of the 233 removed, 189 occurred in windows containing a point at least 8 px or half the measured aircraft width from the intended position, whichever distance was greater. All 190 windows crossing this proximity threshold came from one underlying passage. We retained them. Proximity does not provide an independent identity label.

| Injected change | New with measured points | New with reference points | New in both | Measured only | Reference only |
|---|---:|---:|---:|---:|---:|
| 25 m forward | 920 | 828 | 794 | 126 | 34 |
| 25 m behind | 809 | 872 | 773 | 36 | 99 |
| 25 m right | 10,346 | 10,545 | 10,312 | 34 | 233 |
| 25 m left | 10,346 | 10,545 | 10,312 | 34 | 233 |

Within each choice of image point, a new warning requires an initially quiet control on the same reports. Both the unshifted and shifted decisions can change. For example, with 25 m rightward, every usable window warned under both choices of anchor. The difference in new warnings arises entirely from changes to the control.

The [component analysis](PROJECTION_TERMS.md) separates the unshifted residual into anchor error, motion from the exposure to the measurement epoch and projected report error. The last term alone reached threshold in 507 of the 523 common warnings.

## Statistical interpretation

The nine passages repeat across cameras and skies. The [calibration code](../airwatch/lag_study.py) crosses six analytical optical realizations with sixteen donor report histories. The [target packet generator](../airwatch/pixel_clock_study.py) produces 96 target histories per passage. These are repeated measurements. Omitting a calibration index also removes the corresponding target draws, so the resulting ranges cannot isolate a single variance component.

| New forward warnings per scheduled window | Full | Minimum after omission | Maximum after omission |
|---|---:|---:|---:|
| Equal passage weight, omit one of nine passages | 6.95% | 5.39% | 7.81% |
| Pooled, omit one of six donor image indices | 5.81% | 5.51% | 6.05% |
| Pooled, omit one of sixteen donor report indices | 5.81% | 5.70% | 5.94% |

These descriptive ranges are not confidence intervals. The change in the unshifted warning fraction from replacing anchors was −1.26 percentage points of scheduled windows when pooled and −1.52 points with equal passage weights. The latter ranged from −1.72 to −0.08 after omitting one passage. Only five passages had fewer unshifted warnings after substitution, three had more and one tied.

## Reproduction

The [replay](../airwatch/projection_anchors_study.py) checks identities of the reference and packet archives. It reproduces both observed and substituted decisions independently by direct projection and by adding the mean signed anchor difference to each recorded residual. All 633,600 paired windows across 55 recordings, two profiles, four clocks and five displacements matched within the numerical checks. The [private archive](../airwatch/projection_anchors.py) retains observed and reference coordinates, masks, reasons and vectors. Parent links recover the reports and simulated schedule. In the aggregate CSV, subset `all` includes unavailable windows, while `near` and `flagged` partition usable windows. Differences are reference minus measured in percentage points per scheduled window. Suffix `_new` refers to new warnings.

The first command checks the published tables using NumPy. The next two require the original private archives and fresh destinations. Use a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_projection_anchors airwatch.test_projection_omissions
python -B -m airwatch.projection_anchors_study Results/report-projection.sqlite Results/vectors.sqlite Results/pixel-clock.sqlite Results/anchors.sqlite Results/projection_anchors.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.projection_omissions Results/anchors.sqlite Results/projection_omissions.csv
```
