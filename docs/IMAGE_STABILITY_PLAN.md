# Sensitivity to changing the calibration sample

[Bootstrap results](IMAGE_STABILITY.md) · Original plan recorded in commit `9689a60`.

Use the saved [extended clock models](IMAGE_BROAD.md) and first compute the maximum score over the twelve scenarios for each unshifted calibration history. Hold weights and evaluation data fixed. Draw 2,000 bootstrap samples of the 64 calibration timing seeds with replacement. Each seed keeps its views, nine histories per view and twelve channels together. Use the same draw for all methods.

Recalculate each method's ninth-largest control score and require a strict exceedance. Count control histories flagged under any of the twelve challenges and under the separate 1.70–2.40 s clock challenge. Recompute the first selected pair for the 0.95–1.65 s scenario and score estimates within 5 m in both directions, including missed responses. Compare paired counts for the retrained and recalibrated direction rules. Check original counts against the published tables first.

This is an exploratory sensitivity check. Its percentile ranges condition on the fixed evaluation views, training weights and original sample of rare timing faults. They cannot estimate uncertainty from a new camera or provider.
