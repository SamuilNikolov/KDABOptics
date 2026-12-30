# Protocol for missing comparisons and view limits

The [projection study](REPORT_PROJECTION.md) showed that large lateral offsets reduce support. This audit asks where a comparison became impossible, without changing any warning decision or assigning a cause to missing evidence.

Use the original fixed-threshold observations, optical locks, report schedules and packet masks from both profiles and all four clock settings. Guarded with shared timing is primary. Compare unchanged reports and signed 25, 60 and 100 m shifts, preserving the full set of tested levels. Do not apply a motion screen.

## Partition the denominators

For each scheduled report follow this order.

1. Require a resolved two-second optical lock, separating empty, short and tied prefixes.
2. Require receipt, then an estimated timestamp at or after the optical lock.
3. Require a recorded exposure in the existing ±50 ms tolerance without using an exposure after receipt. Distinguish this requirement from the presence of the chosen track in an eligible exposure.
4. Require the projected report to be inside the calibrated active image. Otherwise it supplies no residual.

Classify a scheduled report by its first unmet requirement. For each disjoint four-report window, count surviving reports after each requirement and assign the first stage leaving fewer than two. Windows and reports have different denominators. A stage may receive the window even if an earlier stage already removed some reports. This accounting order is a convention, not a causal attribution.

## Paired comparisons

For each treatment require the reconstructed four-bit packet masks and support to match the parent archive. Against the unchanged control count newly unsupported windows, newly supported windows and those supported with a changed inclusion mask. Among supported shifted windows separate first-threshold crossings on unchanged masks from alerts on changed masks and alerts without a usable control. Preserve the existing five-unit cutoff. Compare coverage with equal passage weights and count passages losing any support.

Use no simulator identity or intended target coordinates in the partition. A missing selected track does not prove a missed aircraft detection. An out-of-image projected point describes the report under the assumed calibration. It cannot certify physical absence, interference or a navigation fault. Retain all exposure, report and window links privately. Publish only aggregate counts and reproducible code.
