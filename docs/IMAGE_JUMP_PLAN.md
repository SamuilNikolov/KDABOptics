# Independent clock faults and source mistakes

[Evaluation results](IMAGE_JUMP.md) · Original plan recorded in commit `92c4870`.

Record this plan before producing the 897000–897119 evaluation panel. Use a frozen 99% source sensitivity assumption with a 1% rejection rate for good timestamps. The reader never sees a clock fault flag, simulated age or injected displacement. Hold camera links and the existing two-report distance estimate fixed as functions of delivered data.

## Primary comparison

For each history, draw a signed 0.2–0.9 s clock step with a start 2–12 seconds into the delivery timeline, independently of displacement onset. Add 5% pulse substitutions. Compare the previous [logistic classifier](IMAGE_QUALITY.md) recalibrated on harder controls to a new 20-unit network trained to recognize direction and to recognize estimates within 5 m. Use the direction output for the primary test. Score the first accepted pair in each arm independently.

Apply the same per-history limit to both scores. Allow at most eight false histories among 8,064 training-view calibration controls, taking the maximum across clean, 5% pulse substitution, three-second substitution, permanent substitution, simultaneous 600 ms jump with and without substitutions, and the independent step with and without substitutions. Include the same control union on the held-out timing panel.

Measure the paired change in backward support within 5 m for the independent step with 5% substitutions. Require correct camera links for the pair, actual shift and estimate over 10 m in the right direction and a quiet matched control. Include all 10,800 histories per direction, even when no pair was usable. Report forward results and false controls. Use ten blocks of 12 timing seeds for paired standard errors. Timing draws are new, the synthetic views are reused.

## Secondary analyses

Compare fixed safety margins, a retrained logistic model and the network distance output. Test whether source reliability falling to 90%, a clock that ramps, doubled timing jitter, or an independent step above the training range undermines the result. Retain the original source-only calibration for comparison. Label these comparisons exploratory.
