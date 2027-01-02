# Does the fitted lateral component change sign when the shift is reversed?

The [first-warning analysis](PROJECTION_VECTOR_AXES.md) found 2,401 correct rightward and 2,707 correct leftward signs in 3,839 replays with warnings. The [signed distance check](PROJECTION_NORMAL.md) found that the opposite shifts first warned at the same time within each replay. At the end of 3,445 complete encounters, [3,105 fits](PROJECTION_VECTOR_SIGN.md) gave the correct sign under both shifts. These observations motivated an exploratory comparison. The first and last totals refer to different samples.

## What is already determined

Use the true rightward unit vector $u$ only for scoring. For the unshifted horizontal fit $\hat d_0$, let $e=u^\mathsf{T}\hat d_0$ in meters. On a fixed rank-two design, separate constant displacements $+25u$ and $-25u$ give fitted components $e+25$ and $e-25$. A zero component counts as incorrect. The two signs are both correct exactly when $|e|<25$. If $e\geq25$, only the rightward sign is correct. If $e\leq-25$, only the leftward sign is correct.

Thus the first-warning count for both signs is already implied by the marginals, $2401+2707-3839=1269$, subject to verifying the shared design. On the normal to the mean bearing, replace 25 by $25|u^\mathsf{T}n|$ and require a nonzero projection. Changing the scoring axis changes the quantity being measured. A correct transverse sign cannot identify the sign of a general displacement across the course.

## What needs to be measured

* Keep the original 5,280 Guarded replays, shared timing correction, signed distances and scaled threshold of five. Compare the two separate 25 m lateral shifts. Reconstruct the first warning from the image residuals in each stream independently. Require identical masks and first decisions before combining opposite signs. Keep unobserved, quiet and unavailable outcomes separate. The 602 unshifted warnings do not exclude an encounter.
* Compare both lateral signs at the first warning across all replays. Also give the number correct on the normal to the mean bearing at that same cutoff. Do not select or refit the track using either shift or the control.
* The primary time comparison uses the **same 3,445 complete encounters** at 6, 10 and 14 s. Count those with both signs correct, only right correct, only left correct or a fit unavailable. Compare each later cutoff with the first. Report gains and losses separately. The difference in counts alone cannot show whether waiting ever loses a correct pair. Give the same comparison for the 2,971 complete encounters with quiet controls. Both restrictions depend on later observations.
* Fit each displaced stream through each specified cutoff using only the available pairs up to that time. The estimate uses no course or control information. Use the existing singular value criterion and retain rank loss explicitly. Check that the first warning for both directions was at 6 s for every complete replay. Include earlier isolated pairs when calculating first estimates for partial encounters.
* For the change between 6 and 14 s on complete encounters report the pooled difference in percentage points, its range after omitting one passage at a time and the mean of the nine passage differences. Report the number of passages improving. Repeated histories share images. The omission range describes these development passages and is not a confidence interval.

## Checks and interpretation

Reconstruct decisions and included reports, then verify the signed estimates both by direct fits of the displaced streams and by the unshifted fit plus or minus the displacement. Test the strict boundary, rank loss and invariance to later observations. Independently solve the bearing equations before interpreting the aggregate transitions. Reconcile the first and final counts with the earlier results, including the [quiet-control comparison](PROJECTION_VECTOR_FIRST.md). Publish aggregate frequencies without recording or report identifiers.

The comparison uses opposite copies of one history. A field observer sees one stream. At a later cutoff the fit can use additional reports, a wider range of bearings and different optical errors. The calculation measures their combined effect over these trajectories. It does not prescribe a delay before warning, assess a change in the warning threshold or attribute a position discrepancy to its cause.
