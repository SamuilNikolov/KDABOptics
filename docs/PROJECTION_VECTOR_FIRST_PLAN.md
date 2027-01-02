# Was the sign of a displacement available when a window first triggered a warning?

The [end-of-encounter comparison](PROJECTION_VECTOR_SIGN.md) gave 368 correct forward signs and 459 correct rightward signs among the same 498 encounters. It used the whole recording period assigned to the reports. This plan fixes how to compare those results with fits restricted to observations available at the first positive decision. The final signs and marginal warning counts are already known.

## Available information

The archived [comparison](../airwatch/report_projection.py) selected one Guarded track from the first two seconds of imagery, before any scheduled receipt. The [bearing calculation](../airwatch/projection_bearing_study.py) retained a horizontal bearing, an exposure index, a report mask and a signed distance before the approach correction. The [archive of fits](../airwatch/projection_vector_study.py) has separate estimates for each block and one complete fit. It lacks a cumulative fit through the second block. Refit from the original observations at every cutoff.

Use the original shared age estimate from separate turns of other aircraft as a fixed input. Do not select or refit the track, age estimate or threshold using the displaced reports. Verify that every retained exposure follows track selection and is no later than its own scheduled receipt. Exposures are assumed available without processing delay. The question concerns the information in the archived stream, conditional on this calibration.

## Cutoffs and inclusion

* Retain the original 1 Hz schedule at seconds 3 through 14. The three disjoint windows close at 6, 10 and 14 s. A window needs at least two valid pairs. A scaled residual norm of at least five gives a warning. A missing last report does not postpone the scheduled decision.
* Use the two constant 25 m shifts, forward and rightward, in separate copies of the reports. Keep identical masks in both copies and the original control. Reconcile all 5,280 replays, including 1,441 empty, 394 partial and 3,445 complete encounters. Of the complete controls, 474 warned and 2,971 remained quiet throughout.
* The primary comparison uses the 498 complete quiet controls that acquired warnings under both shifts. Compare each displaced fit at its own first warning with its final fit. Also compare both shifts at the same time, first at 6 s and then at the first forward warning. Every eligible rightward replay warned in the first window. Include all 2,971 new rightward warnings as a secondary comparison and keep the 2,473 encounters without a forward warning visible.
* This selection depends on later observations, including the complete control. Compute the fit and warning for each displaced stream using only data available by its cutoff. The evaluation sample cannot be identified at that time. The [step and ramp study](PROJECTION_ONSET.md) uses moving windows and a delayed onset. Its times are separate.

## Measurements and checks

At each cutoff fit one constant east and north displacement by [least squares](../airwatch/projection_vector.py) on all included pairs through that cutoff. Supply only the bearing and signed distance for that displaced stream. Count the sign as correct for a strictly positive dot product with the simulated shift. Use the true direction only for scoring. Preserve zero dot products as unsuccessful and report unavailable fits separately. Apply the original rank tolerance, the largest singular value times the number of included rows times double precision machine epsilon. Count a missing fit in the denominator.

For each shift report the number of first warnings in each window, correct signs at that window and at the end, and changes in both directions. Count the encounters with both, just one or neither sign correct at their own first warnings. Report how much the paired contrast changes on omitting each passage. The nine simulated passages share motion with detector development and reuse reports across recordings. Omission ranges describe sensitivity within these passages.

Check the final signs against the published joint counts. Independently reconstruct the sign using the unshifted fit plus a constant displacement on the same rows. Verify that later observations cannot change an earlier fit, including when later reports would restore rank. Stop on any inconsistency. Publish only aggregate frequencies. A correct sign alone places no useful bound on the magnitude or the cause of the discrepancy.
