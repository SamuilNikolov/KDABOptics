# A horizontal image check can miss a change in reported height

**Raising the reported position 25 m triggered 9,588 new warnings with the calibrated norm and one with the horizontal component.** This comparison used the 10,183 windows where both controls were quiet and the same reports contributed. In the same windows a 25 m forward change triggered 592 and 1,872 warnings, respectively.

[Design before replay](PROJECTION_HEIGHT_PLAN.md) · [Results](metrics/projection_height.csv) · [Paired analysis](../airwatch/projection_height.py) · [Reprojection](../airwatch/projection_height_study.py) · [Tests](../airwatch/test_projection_height.py)

## What changes in the image?

The horizontal pixel coordinate is the principal point plus focal length times the ratio of horizontal camera coordinate to depth. With a horizontal optical axis and no roll, a change in world height affects neither numerator nor denominator. Even then a projection may leave the image vertically. All 55 simulated Guarded recordings used slightly downward pointing cameras. The elevation of the optical axis ranged from −0.84° to −0.14°, computed from the inverse sine of its up component. We projected the full three-dimensional position anew for each case.

We retained the [shared estimate of report age](REPORT_PROJECTION.md), the same 96 simulated report histories per passage, and the original measured image points. Each offset changed the local up coordinate in meters after the simulated measurement error. Optical selection received no report data. The [calibration](PROJECTION_AXIS_CUTOFF.md) used the 95th percentile of each score on the other four aircraft seeds. The cutoffs remained fixed. These shifts are geometric test inputs. They do not model an altimeter or validate an altitude conversion.

## Height alone

Guarded with shared timing had 11,102 usable controls out of 15,840 scheduled windows. The calibrated norm warned in 577 controls, the horizontal score in 622. Each score can therefore have a different quiet baseline.

| Height change | Usable | New with norm | New with horizontal | Quiet under both and matched | Norm on common set | Horizontal on common set |
|---|---:|---:|---:|---:|---:|---:|
| −25 m | 11,084 | 10,185 | 0 | 10,156 | 9,843 | 0 |
| −10 m | 11,102 | 3,609 | 0 | 10,183 | 3,291 | 0 |
| +10 m | 11,102 | 3,513 | 0 | 10,183 | 3,195 | 0 |
| +25 m | 11,102 | 9,930 | 1 | 10,183 | 9,588 | 1 |

A 25 m decrease removed 18 usable windows and changed the contributing packets in 48 more. Of these 66, 27 had two quiet controls. The original fixed norm at five gave 10,322 new responses for a 25 m decrease and 10,316 for an increase, each against its own controls.

The horizontal component gave fewer new responses than the calibrated norm on every passage for both 25 m height shifts. For the increase, the difference was −62.68 percentage points of scheduled windows, or −57.15 points with equal passage weights. Omitting one passage gave −62.32 to −52.33 points. Omitting an aircraft seed gave −63.42 to −48.45 points. With the additional 100 ms of hidden age, the two scores produced zero and 9,567 new warnings on 10,148 common quiet windows for the increase. With Silhouette and shared timing, the corresponding counts were zero and 2,074 on 10,279 common quiet windows.

## Adding a forward change when the height is already wrong

We next shifted the reports forward by 25 m relative to a control at the **same** height. All three rows retained 11,102 usable windows with identical contributing reports. The loss of incremental warnings with the norm cannot be attributed to missing observations in this comparison.

| Height of both streams relative to original | Norm warnings before forward change | Norm new forward | Horizontal warnings before forward change | Horizontal new forward |
|---|---:|---:|---:|---:|
| −10 m | 4,026 | 644 | 622 | 2,053 |
| Unchanged | 577 | 773 | 622 | 2,052 |
| +10 m | 3,905 | 364 | 622 | 2,052 |

The norm lost 663 of its original 773 forward responses at +10 m. Of the 663, 562 now had a warning for height alone and 101 had a quiet control and no forward warning. Another 254 windows gained a forward response. Restricting to the 7,012 controls quiet at both heights changes the interpretation. The number of forward warnings **rose** from 211 to 335 on that subset. Neither the raw alarm total nor the fraction on selected quiet windows alone describes the incremental contribution of the forward shift.

These are paired comparisons on nine simulated passages used during detector development. The horizontal component alone gives little protection against height discrepancies here. A warning with the two-coordinate rule cannot establish which input was wrong. The use of a horizontal rule as a replacement is unsupported.

## Reproduction and columns

```powershell
python -B -m unittest airwatch.test_projection_height
python -B -m airwatch.projection_height_study Results/anchors.sqlite Results/cutoffs.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/height.sqlite Results/projection_height.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Replay requires the four private archives and new output paths. The original timing and camera records, detector observations and threshold folds remain linked by hashes. Records preserve signed means, inclusion masks, outside-image bits and decisions including missing code 255. The last two dimensions index 96 histories and three windows. Height precedes horizontal case. Decisions additionally index the rule first.

The rule `fixed` is the original five-unit norm. The other three rules use the calibrated 95th percentiles. Rows with `axis=control` compare height alone against the original unshifted stream. Here `reference_new` is the count for the calibrated norm at the same height change. Other rows compare horizontal shifts against controls at that row's height. Their reference is the same rule and horizontal shift with no height error. The common set requires both control comparisons quiet and all packet masks identical. Lost responses are partitioned by unmatched support, existing warning, differing packet masks across the two comparisons, then failure on the common quiet set. Omission ranges keep all thresholds fixed. Undefined percentages are blank.

A separate calculation reconstructed each image point using scalar pinhole quotients and the archived camera basis, rebuilt the exposure measurements from detector tracks and verified all 6,336,000 scheduled decisions. The maximum absolute difference in scaled coordinates was below 1e−12. All 400 aggregate rows agreed, including 20 with no common quiet denominator.
