# Does the component along the viewing direction reverse a lateral sign?

The paper reports a correct rightward sign in [every usable window](metrics/projection_display_overlap.csv) for the signed distance and in [2,401 of 3,839 first warnings](PROJECTION_VECTOR_SCHEDULE.md) for a fitted horizontal displacement. Those calculations use different observations and different axes. This exploratory comparison was specified after seeing those totals. Its purpose is to explain their difference on the existing nine simulated passages.

## Observations

Retain the 5,280 scheduled Guarded replays with the shared timing correction. Examine separate copies with a 25 m shift to the right and to the left of the simulated course. Use the unshifted copy to check the uncertainty calculation. Reuse the frozen optical track, exposures, errors and report masks. Check all three masks and reproduce the archived decisions from the two residual coordinates with the original threshold of five.

Stop each stream at its own first warning at 6, 10 or 14 s. Keep the unobserved, quiet and unavailable outcomes separate. Include partial encounters and those in which the control warned. Do not select by the other stream, the quality of the fit, a future observation or knowledge of the shift. Preserve the original sign convention for the signed distance. Check that the selected windows show approaching motion. Retain the direction as undefined if a projection used to orient the comparison is zero.

## Three changes at the same decision time

First compare the mean signed distance in the warning window with its mean over every valid pair through that window. This isolates the addition of earlier observations. Include earlier single pairs even if their windows were unusable. Next compare the mean over all these pairs with the component of the ordinary least squares estimate perpendicular to their mean bearing. Finally, keep this fit fixed and change the axis onto which it is projected.

Let $\mathbf b$ be the normalized sum of observed horizontal unit bearings through the warning. Set $\mathbf n=(-b_N,b_E)$ for an approaching aircraft. This sign agrees with the reversal in Section IV-D. Compute $\hat{\mathbf d}$ and its report covariance $C$ from the same pairs as in Section IV-E. The imposed shift enters only after fitting. With $\mathbf u$ the unit vector in the imposed direction,

$$
\mathbf u^\mathsf{T}\hat{\mathbf d}
= (\mathbf u^\mathsf{T}\mathbf n)(\mathbf n^\mathsf{T}\hat{\mathbf d})
+ (\mathbf u^\mathsf{T}\mathbf b)(\mathbf b^\mathsf{T}\hat{\mathbf d}).
$$

For either shift a strictly positive sum gives a correct sign on the course axis under test. Compare this with the sign of the first term alone. Verify that $\mathbf u^\mathsf{T}\mathbf n$ agrees with the side imposed in each replay. Report both kinds of change. Count a reversal when the first term is positive but the sum is nonpositive. Count a recovery when the first term is nonpositive but the sum is positive. Separately count any exact zero. Check the identity for every fit. A change of sign in this step uses identical observations and an identical estimate.

## Uncertainty and verification

Project the same nominal 95% ellipse onto the normal and the imposed axis. Orient the normal toward the displacement for scoring. For each axis count projections wholly positive, wholly negative and containing zero. For the unshifted stream, count exclusions of zero across the measured bearing. Keep scheduled and warned denominators visible. The covariance covers the specified serially correlated report noise alone. It does not account for optical selection, association or timing, and the decision time depends on the observations.

Publish joint outcome counts and anonymous passage totals. Reconcile control and rightward results with the [first-warning ellipses](PROJECTION_VECTOR_ELLIPSE.md), both shift schedules with the [encounter counts](metrics/projection_encounter.csv) and window signs with the [signed distances](metrics/projection_display_overlap.csv). Report how the fraction of reversed signs among first warnings varies on omitting each passage. Test an exact reversal, its converse, rank loss, missing observations and invariance to later reports. Independently reconstruct the frequencies before interpreting them.

A normal component measures separation from the line of sight. It cannot determine the full displacement or establish that a lateral shift caused the separation. Changing the scoring direction is a geometric diagnostic. Neither streaming performance nor generalization to new flights is under test here.
