# Why did only four paths account for the changes?

**KD-631.** All of the changes in the [oblique lateral comparison](VIEW_LATERAL_AGE.md) came from four of ten paths. This retrospective diagnostic asks whether the unchanged decisions on the other paths could be explained by their distance from the fixed threshold. The concentration of changes and the pooled counts are already known.

## What can be checked without fitting a threshold?

For a given lateral offset, let **a** and **b** be the two-dimensional mean image residuals, in the scaled units of the paper, at nominal age and with 100 ms of added age. Let S be the length of **a** and D the length of **b** − **a**. The second score lies between |S − D| and S + D by the triangle inequality. The warning rule includes equality at five.

* If S is at least five and S − D is at least five, the nominal warning must persist for any perturbation of length at most D.
* If S is below five and S + D is below five, the nominal quiet decision must persist under the same restriction.
* For the remaining windows the bound permits a crossing. Count the observed gains and losses and report how often the decision remained unchanged. No window certified by the bound may change its decision.

This uses the actual perturbation in each replay. It cannot certify performance for a new flight or supply an online estimate of unknown latency. It does not explain the sign of a crossing. A perturbation nearly tangent to a circle of constant score can have very little effect on that score.

## Fixed comparisons

1. Retain the same 2,692 matched windows, four quiet controls, lateral signs relative to the delay contribution and the two camera sites. Use the actual signed residuals and the original cutoff. Verify every gain and loss against the [paired count table](metrics/view_lateral_age.csv).
2. Count the paths and windows with any change, a possible change according to the bound and a guaranteed unchanged decision. Separately tabulate the original [speed groups](../airwatch/view_geometry_lag.py) of 32–44 and 72–77 m/s. Include the number of paths with both signs unchanged, without releasing individual path results. Report starting scores and perturbation lengths with the decision counts.
3. Keep repeated reports and shifts paired. Never add path counts across two signs or sites. The design sets horizontal range at the midpoint proportional to speed. Aircraft type, range and other motion characteristics can therefore differ between groups. Do not interpret group differences as the effect of speed alone.
4. Verify the inequalities on hand calculations, including a warning exactly at threshold, an exact transition to the threshold, an insufficient perturbation and a rotation that preserves the score. Publish only aggregate results. No detector, new image or field measurement enters the diagnostic.
