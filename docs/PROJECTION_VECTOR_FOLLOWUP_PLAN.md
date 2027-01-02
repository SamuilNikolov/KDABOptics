# What can be reported after the first lateral warning?

The [fixed-count analysis](PROJECTION_VECTOR_SPAN.md) required observations in all three windows. A receiver cannot apply that condition at the first warning. This exploratory comparison keeps all 5,280 simulated replays in the denominator and asks what information has accumulated by a fixed delay after the warning. It reuses 55 recordings of nine development passages. Neither the detector nor the warning threshold changes.

## Observation rule

1. Use the original Guarded image track selected without the reported coordinates and the original shared correction for age. Keep packet losses, measurement errors, pairing, the order of the scheduled 1 Hz receipts and all unshifted warning decisions. A valid pair is a receipt matched to an optical measurement by the original rule.
2. Keep the two separate copies displaced 25 m to the right and left. Verify that both copies have the same valid pairs and first warning. Only the rightward copy warned in every window with two or more pairs. A later update does not require either copy to warn again. Never use the control to trigger a fit.
3. At the first warning and again 4 and 8 s later, fit the east and north displacement on each copy separately. The windows close at 6, 10 and 14 s. At each cutoff include every valid pair through that time, even a single pair from a window that could not issue its own warning. The fit receives neither the true course nor the imposed shift. Use the original rank test.
4. Only the evaluator checks whether the fitted component across the course is strictly positive on the rightward copy and strictly negative on the leftward copy. Call this event **both signs correct**. At rank two check the event independently by testing whether the magnitude of the unshifted component is below 25 m. A zero component fails the corresponding sign test.
5. For each cutoff, flag whether an unshifted warning occurred by that time. A later control warning cannot modify an earlier result. Control flags are for evaluation only.

**Correction after the timing check.** The original plan incorrectly extended coincidence of the first warnings to every later decision. The full-history equality check failed before the comparison was tabulated. [Table I](../paper/manuscript.pdf#page=6) records 11,102 rightward warnings and 11,074 leftward warnings. For 28 histories the leftward copy was quiet in the second window after warning in the first. All 28 remained eligible for the scheduled fit. The common first warning, update times, observations and scoring rule are unchanged.

## Accounting

A replay can lack a triggering warning. A requested cutoff can also fall after the final recorded window. Count both outcomes explicitly. For example, an initial warning at 10 s allows a check 4 s later. There is no observation at 18 s, even if the 14 s fit was accurate.

Within the recorded period, distinguish no new pair in the most recent window, one new pair and at least two. With no new pair the previously fitted value is unchanged. Record it as **held** and exclude it from the count of updated estimates. With one new pair a prior warning permits a new cumulative fit but there is no new window decision. Count unavailable fits separately. After a gap the next window with a pair can again supply an update. A new pair need not change the estimate or supply an independent exposure.

* For each delay report the number of updated estimates with both signs correct as a fraction of all scheduled replays. Also give the fraction among updated estimates. Include separate right and left counts. Check the effect of counting held estimates and of requiring at least two pairs in the latest window. Neither convention extends the recording.
* Report how many current estimates followed or coincided with a control warning and how many of those had both signs correct. On the same updated sample at each follow-up count gains and losses of both signs relative to the first warning. Show losses of coverage separately from changes in direction.
* Compare the initial and 8 s counts per scheduled replay by passage. Give equally weighted passage differences and the pooled range omitting each passage in turn. These descriptive comparisons include variation in follow-up availability. They are not confidence limits.

## Checks and limits

Reconcile the initial results with [the first warning](PROJECTION_VECTOR_SCHEDULE.md) and [the reversal study](PROJECTION_VECTOR_REVERSAL.md), including the cumulative results on complete encounters. Reconstruct the public table independently from the unshifted measurements. Verify that changing later observations cannot change earlier evaluations. Retain only anonymous aggregate counts.

These are scheduled times, excluding processing delay. The comparison asks whether a new pair contributes to a fit, without asserting that the position is recent. It cannot validate association, estimate field performance or identify a cause of the displacement. Attributing improvement entirely to waiting would ignore changes in viewing direction, receipt errors and the sample that remains observable.
