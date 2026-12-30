# How stable are warnings under a common time offset?

This secondary analysis follows the [primary projection replay](REPORT_PROJECTION.md) and [proposed rooftop protocol](ROOFTOP_VALIDATION.md). We have seen the aggregate results at zero added offset and the effect of hidden target age. Before inspecting retimed decisions, specify the following comparison.

## Question and scope

For how many of the original 920 new Guarded warnings at 25 m forward does a new warning persist for every common alignment offset from −25 through +25 ms? Determine whether loss of timing support, a changed control decision or a quiet shifted decision accounts for the difference. Compare with 25 m rearward and both lateral directions. Repeat for Silhouette and for both profiles with the additional hidden 100 ms of target age. Report the unshifted warnings separately.

Use the original 55 recordings, nine simulated passages, 96 target histories and three four-report windows per history. Condition on the frozen camera track, lock and original receipt schedule. Add a constant to the estimated state epoch used to select the camera exposure. A positive offset asks for a later image. Preserve receipt and lock cutoffs in the original camera timeline. Keep all projected positions, target timing, losses, track observations and optical uncertainty unchanged. This perturbation isolates time association after acquisition. It does not simulate a different camera frame rate, a new track lock, drift, independent frame jitter, receipt reordering or a change to the calibration algorithm.

## Sampling the entire interval

A source check before analysis established that all shared corrections are multiples of 25 ms within floating point precision and lie between 325 and 675 ms. Receipts occur at integer seconds. Recorded exposures have integer 30 Hz indices. Thus frame midpoints, exposure eligibility boundaries at ±50 ms and estimated epochs all lie on a 1/120 s lattice. Changes in the selected frame or its eligibility can occur only at these boundaries. Check the boundaries and the midpoint of each open interval between them. The 13 offsets from −6 to +6 in units of 1/240 s cover the distinct cases, including exact ties and inclusive limits. Use integer arithmetic for this check, with earlier-frame ties. Confirm equivalence to the original matcher at all 13 offsets and reproduce the archived zero-offset masks and residuals. Fail if the lattice assumptions do not hold.

## Paired outcomes

At each offset, a new warning requires at least two reports with identical membership in control and shifted windows, a quiet control, and a shifted score of at least five scaled units. Include all 15,840 scheduled windows per profile and timing condition. Publish counts by offset and summarize the intersections over offsets. Offset samples are neither repeated trials nor equally probable time errors.

For a new warning at zero, classify in the following order. Record any loss of matched support, any new control warning among the remaining cases, then any quiet displaced decision. The rest persist. Also count changes in packet membership relative to zero and persistence with unchanged membership. A surviving warning need not use the same frames. Tabulate new responses possible at any offset and those possible only at nonzero offsets. Give the corresponding unshifted any and all warning counts. Compare the pooled result with equal-passage weighting and delete one underlying passage at a time. Preserve offset, frame index, residual and mask arrays privately. No threshold selection, independent-flight inference or field accuracy estimate is planned.
