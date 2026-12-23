# Can we report a useful lower bound when measurement errors change?

[Refit895](ONSET_REFIT.md) covered 95.75% of measured analytical transfer changes with a pooled allowance. Coverage fell to 80.41% when the scale of a persistent position error doubled, even though the observed trajectory retained the same underlying motion. The estimate of step uncertainty comes from smooth residuals on each side. A scale transition can look exactly like a spatial offset and leave small residuals on both sides. The original development results prompted this follow-up, so this is a reanalysis. No field calibration or blind validation is implied.

## Development protocol

Keep the same alerts, split assignments, timing segment and credited first responses. Focus on Linked, Optical and the separate ENU report fit. Use only the originally designated analytical calibration half for all parameter choices. Fit each model separately, using the same eligible paired first alerts as Refit895. Exclude radial-only interventions, ramps and controls. Within each sensor profile, pool both families, both delays and all eligible abrupt changes. Include late decisions, wrong directions and wrong splits.

Compare five radius rules, in metres, for a fitted scale s.

| Rule | Radius | Calibration |
|---|---|---|
| Pooled | k s | Existing overall empirical 95th percentile |
| Worst profile | k s | Largest of eight profile-specific 95th percentiles |
| Constant | b | Largest of eight empirical error 95th percentiles |
| Floor | max(b, k s) | Search integer b from 0 to 30 m |
| Quadrature | √(b² + (k s)²) | Same grid |

For each trial floor find the smallest nonnegative multiplier meeting the 95th empirical percentile criterion in *every* calibration profile. For the maximum rule, set the needed multiplier to zero for each error already inside the floor, otherwise use error divided by fitted scale. For quadrature use the square root of the remaining squared error divided by fitted scale. Apply the same higher order statistic used for the original study. Round outwards by a numerical tolerance. Minimize mean radius over calibration examples, breaking ties by smaller floor. Do not use the actual profile when forming an online bound.

Report for each method and setting the number of covered first measurements, zero-excluding bounds, bounds that both cover the target and exclude zero, and the size of the allowance. Also report the count of incorrect signed vertical exclusions on the ENU fits for lateral changes where geographic vertical displacement is exactly zero. For camera observations use the factors unchanged, including on squalls. Keep the repeated recordings and sensor draws explicit. A large radius can cover many targets yet fail to distinguish any meaningful discrepancy. Compare that tradeoff directly. Never use the resulting bounds to assign a cause to the discrepancy.
