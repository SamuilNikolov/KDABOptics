# Equal-budget follow-up plan

[Evaluation results](IMAGE_JOINT.md) · The original plan was recorded in commit `e876f5f`.

The [first follow-up study](IMAGE_CONFIRM.md) gave the delayed model a second opportunity to raise an alert. This comparison uses one empirical limit on **either stage firing in any calibration condition for the same history**. Record the plan before generating seeds 895000–895119. Use the frozen early and late direction networks and the same 8,064 calibration histories as before. Do not refit the networks.

## Primary comparison

Use the strict 0.1% target, calibration over the six original conditions plus a 30% shift toward pulse time and 900 ms clock steps. Compare the immediate network alone with the following two-stage rule.

1. Subtract each stage's earlier fitted logit cutoff at that budget. Never use a missing score as a valid logit.
2. In each calibration control take the maximum available margin across both stages and all conditions. Use a strict greater-than cutoff at the ninth largest maximum. For the immediate-only comparator, repeat using only the first stage.
3. At replay, issue immediately when the first score clears its fitted boundary. Otherwise wait for the single permitted follow-up using the frozen candidate. The later evidence can never cancel an accepted immediate decision.

The primary outcome is the paired change in **backward shifts supported within 5 m** at 5% pulse substitutions. The matched control must remain quiet. Include every shifted history in the denominator. Report false controls, paired directional support and forward costs alongside that change. Show one standard error over ten blocks of 12 seeds. Count histories with a false call under any of the eight calibration scenarios on test as a separate safety check.

## Secondary comparisons

Use the original six calibration conditions, a 0.5% budget, the old unadjusted combination, a delayed stage restricted to negative estimates, and a version giving the late network a two-logit penalty. Evaluate all methods on the same eleven timing scenarios as before. Report the number of delayed calls and extra decision time separately. These secondary comparisons are exploratory. Calibration controls are reused to set cutoffs and cannot validate their own error rates.

All evaluation views are repeated synthetic clips. A fresh timing seed cannot estimate transfer to a new runway, camera or provider. No settings in the tower or any live service are changed.
