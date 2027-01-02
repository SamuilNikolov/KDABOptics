# Does the comparison with the control remove the largest errors?

A first warning on displaced reports need not be new. The [warning schedule](PROJECTION_VECTOR_SCHEDULE.md#when-did-the-unshifted-control-warn) gives the order of the warnings. The [distance comparison](PROJECTION_NORMAL_REFERENCE.md) gives the error at the first warning on each stream. Reporting accuracy only where the displaced stream warned first can change the sample even though every estimate remains fixed.

This is an exploratory analysis. We already know that all 96 errors above 5 m against the report target in each stream coincided with [simultaneous first warnings](PROJECTION_VECTOR_OVERLAP.md) in one recording. Removing those cases must remove that error tail. The open questions concern how many useful measurements the restriction also removes, the effect on estimating the imposed shift and the role of gaps before the first warning.

## Observations and targets

Use all 5,280 recording and history combinations for each of the two primary 25 m shifts, forward and rightward. Keep the 55 recordings of nine simulated development passages, 96 histories per passage, the 1 Hz schedule, Guarded image selection, shared age correction and threshold of five. Compare each displaced stream only with its own unshifted counterpart. Verify identical report and exposure membership.

At its first warning, retain the displaced stream's original estimate using all pairs through that window, including earlier isolated pairs. Score it against both [transverse targets](PROJECTION_NORMAL_REFERENCE_PLAN.md#define-the-targets) on those pairs. Use the existing signed error bins with cut points at 0, 5, 10 and 25 m. Preserve the controls, reference positions and imposed directions for evaluation only. Withhold later observations from the estimate. Never move the decision to a later window if a comparison excludes it.

## Three denominators

Start with all displaced first warnings. Classify the first observed control warning as earlier, simultaneous, later or absent. For each of the following samples count warnings, absolute errors at most 5 m and absolute errors above 25 m for both targets.

1. All first warnings on the displaced stream.
2. First warnings preceding any observed control warning. Include controls with no observed warning through the decision, even if a window was unavailable.
3. First warnings for which every control window through the decision was usable and quiet.

The second and third rules require no observations after the decision. A later control warning and a control that never warned both satisfy the timing requirement. An unavailable window does not certify quiet. Keep replays that never issued a displaced warning in the schedule and separate the unusable from the observed quiet cases.

Report the fraction meeting the 5 m criterion among retained warnings and the fraction of all scheduled replays that both retain a warning and meet the criterion. For each restriction compare the latter fraction with the unrestricted result. Count the qualifying measurements discarded. Include the range of the scheduled difference on omitting each passage. Mark an empty denominator as undefined.

## Checks and interpretation

Reconstruct the pooled counts of cutoff, order and earlier gaps from the [published window frequencies](metrics/projection_vector_schedule.csv). Match the two signed errors jointly by passage and cutoff against the [paired distance counts](metrics/projection_normal_reference.csv). Verify that the excluded and retained counts partition each preceding sample and that the difference in scheduled successes equals the negative of the number of qualifying measurements excluded, divided by the total scheduled. Check the joint frequencies by an independent calculation. Publish only aggregate counts.

An observer seeing one report stream cannot see its unshifted counterpart. These comparisons diagnose selection in the evaluation. They supply no rule for rejecting an operational warning, identifying interference or predicting error on a new flight.
