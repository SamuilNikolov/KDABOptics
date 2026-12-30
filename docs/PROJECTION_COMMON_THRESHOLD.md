# Can one common threshold meet the control and response criteria?

**At most 1,196 of 11,102 usable windows (10.77%) could warn for a 25 m forward displacement while keeping unshifted warnings at or below 5% on these same controls. For a 25 m rightward displacement, all 11,102 could warn.** Both displacements left the same reports in view. At 100 m rightward, coverage fell to 49.84% regardless of the score threshold.

[Plan](PROJECTION_COMMON_THRESHOLD_PLAN.md) · [264 summary rows](metrics/projection_common_threshold.csv) · [Calculation](../airwatch/projection_common_threshold.py) · [Replay](../airwatch/projection_common_threshold_study.py) · [Tests](../airwatch/test_projection_common_threshold.py)

## An upper bound for one score on the observed sample

We retained the primary image-plane norm, all unshifted controls and the original availability test. For $n$ usable controls, at most $k=\lfloor n/20\rfloor$ may warn under the exploratory 5% criterion. Sort the control scores in descending order and denote the $(k+1)$th largest by $b$. Warn only for scores strictly greater than $b$. This keeps ties together. Including $b$ would admit at least $k+1$ controls. Any higher threshold can only remove displaced warnings. Thus no other single threshold on this score can yield more raw warnings at the same control constraint.

This comparison uses the evaluation controls themselves. It quantifies separation on the observed sample. It cannot predict how a calibration will transfer. In particular, it places no upper bound on **new** warnings. Changing the cutoff changes which controls were quiet. The [fixed threshold](REPORT_PROJECTION.md) remains the primary result.

## Guarded with shared timing

Here $n=11{,}102$ and $k=555$. The excluded boundary was approximately 5.57909 scaled image units. Exactly one control was tied at that value. The next lower decision boundary that admits this control would give 556 warnings. The calculation retained all measurements from the recording with [large image errors](PROJECTION_DISPLAY_REFERENCE.md).

| Report displacement | Usable of 15,840 | Raw warnings | Raw / usable (%) | New warnings | Cleared warnings |
|---|---:|---:|---:|---:|---:|
| None | 11,102 | 555 | 4.999 | — | — |
| 25 m forward | 11,102 | 1,196 | 10.77 | 678 | 37 |
| 25 m behind | 11,102 | 1,113 | 10.03 | 598 | 40 |
| 100 m forward | 11,102 | 6,992 | 62.98 | 6,438 | 1 |
| 15 m right | 11,102 | 8,502 | 76.58 | 7,947 | 0 |
| 20 m right | 11,102 | 10,827 | 97.52 | 10,272 | 0 |
| 25 m right | 11,102 | 11,102 | 100.00 | 10,547 | 0 |
| 25 m left | 11,102 | 11,056 | 99.59 | 10,547 | 46 |
| 60 m right | 10,742 | 10,742 | 100.00 | 9,603 | 0 |
| 100 m right | 7,894 | 7,894 | 100.00 | 6,072 | 0 |

New and cleared warnings require identical report membership. At 100 m rightward 3,208 controls lost support. Another 1,607 retained support with different reports. In this case every usable shifted window warned, but only 6,072 were quiet controls with the same reports.

The [exploratory criteria](PROJECTION_THRESHOLDS_PLAN.md) also require at least two-thirds coverage and warnings on at least 90% of usable shifted windows. In either lateral direction 20, 25 and 40 m met both at those individual levels. At 60 m, the rightward shift retained 10,742 usable windows while the leftward shift retained only 10,450, below the required 10,560. Both directions failed coverage at 100 m. Neither forward nor rearward displacements reached the 90% response criterion at any tested level. No direction met both criteria continuously through the largest tested displacement.

## Whole-passage sensitivity

Omitting each passage and recomputing the boundary on the remaining controls gave values from 5.06 to 6.16. The 25 m forward response ranged from 9.28% to 12.98%, and the rightward response from 99.64% to 100%. The rightward case met both coverage and response criteria after seven of nine omissions. The other two failed coverage. All omitted-passage calculations apply to the eight retained passages.

## Reproduction and verification

~~~powershell
python -B -m unittest airwatch.test_projection_common_threshold
python -B -m airwatch.projection_common_threshold_study Results/report-projection.sqlite Results/projection-common-threshold.sqlite Results/projection_common_threshold.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires the matching private projection archive, fresh output paths and a future UTC cutoff. The local archive retains the contributing recordings, boundary, three-state decisions and counts for each sample. Parent links recover the reports, masks and original optical measurements. Public rows give all signed levels for both trackers and four age conditions, each with a separate control boundary. The primary condition is Guarded with shared timing. The columns for level and through-100 m qualification apply only to displacements. The omission columns count qualifying omissions and give extremes across them.

A separate calculation sorted the distinct squared norms and accumulated the frequencies of ties. It reconstructed 37,635,840 scheduled decisions across overlapping samples, including 25,797,303 usable comparisons, and checked all 10,032 public numerical fields, including empty control entries. Tests also recover the original fixed-threshold totals before changing the cutoff.
