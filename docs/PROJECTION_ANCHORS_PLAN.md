# How much do the selected image points change the warning decision?

The [original projection replay](REPORT_PROJECTION.md) compared measured camera anchors with projected simulated reports. The [matched geometry control](VIEW_GEOMETRY.md) used different motions and assumed an ideal observation at every requested time. Neither comparison isolates the contribution of the selected image points in the original recordings. This retrospective diagnostic keeps all original availability and report errors.

## Fixed inputs

Use the original 55 recordings and both optical profiles. The primary condition is Guarded with the shared timing correction, fixed five-unit threshold and control or ±25 m along or rightward displacements. Keep all four original clock settings as sensitivity checks. Retain the same 96 histories and three disjoint four-report decisions per recording. Do not select or refit tracks, change arrival order, fill gaps or adjust camera calibration.

For each matched exposure, project the intended simulated aircraft origin at the **selected image time**. Use the existing 10 Hz position reference and linear interpolation to the 30 Hz exposure timestamp, as in the original retrospective proximity check. Use the original frame and realized camera, independently of any predicted type. A match for which the intended point falls outside the field or the reference interval invalidates this exact-support diagnostic and must be investigated. Leave unobserved frames missing.

Compare two residuals on identical reports. For exposure $s$, let $a_s$ be the selected image anchor and $b_s$ the projected simulated origin. The observed report residual is $r_s=\pi(P_s)-a_s$. Its reference counterpart is $r_s+(a_s-b_s)$. Apply the same four-report mean, retain the exact inclusion mask per treatment, and check the result against fresh projection of the retained simulated reports. Use the true origin only for this downstream calculation.

## Counts and interpretation

1. Reproduce the original supported windows, packet masks and warnings before considering the substitution. Count windows warning under both anchors, only the observed anchor, only the reference point or neither. Preserve unsupported windows in the scheduled denominator.
2. Within each anchor choice count the same paired new warnings as the original test. Cross-tabulate whether a newly triggered warning survives substitution. A control that already warned earns no credit. Preserve the same masks and separate mask changes from genuine transitions.
3. Group by the nine underlying passages. Report the pooled change per scheduled window, the equal-passage difference and the range from omitting a passage at a time. For the primary condition, partition usable windows by whether any included packet failed the original retrospective anchor proximity check. Keep these records in the main analysis.
4. Save matched results, references, missing reasons and source links privately. Publish aggregates and the reproduction procedure. A discrepancy can reflect anchor regression, a physical reference-point offset, an incorrectly selected track or a scene timing error. The substitution cannot distinguish these causes, rescue an unsupported window or measure the benefit of a deployable detector.
