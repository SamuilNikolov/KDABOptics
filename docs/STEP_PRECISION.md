# Does the prior optical offset have to be subtracted in full?

The [linked estimate](ONSET_REFIT.md) fits an unknown constant disagreement on the old side and a step at the report-derived split. Subtracting a noisy intercept can increase error when the link was centered correctly before the step. Conversely, treating the old disagreement as exactly zero hides calibration bias and persistent position error. The two cases are especially different when the measurement error changes at the intervention itself.

## Scope

Keep the exact development gate and decision timestamp selected in [the release study](RELEASE_GATE.md). Keep all first responses, misses, controls, and sustained level estimates unchanged. Only reconsider the transverse vector on a released jump or block. Reuse all 18 packets and the existing trajectory split, estimated solely from the report sequence. Compare each candidate on the same measured history. Use true onset, error scale, aircraft, path and perturbation only downstream of all measurement decisions. There is no claim to recover depth, true ENU altitude or causation.

## Estimators

For each packet project the reported point into the tangent plane at its measured direction. Use horizontal right and optical up. Maintain those local coordinates over the history as in the existing linked fit. Let s be zero up to the estimated split and one from that packet onward. Let Y be the two residual columns.

* **Linked** is the original step fit with freely varying constant intercept and first-order correlation 0.7 per 200 ms.
* **After** is the simple mean of the post-split observations. It treats the baseline as centered and ignores serial correlation.
* **Steady** uses a zero-mean prior for a common offset with 2 m standard deviation and a 3 m correlated residual with correlation 0.9 per 200 ms.
* **Replacement** uses the same common offset and 3 m residual before the split, then an independent 6 m process after it. This discounts any cancellation of report noise across the split.
* **Mixture** uses the arithmetic mean of four covariance matrices. These are Steady, Replacement, a 3 m process with 0.4 correlation, and a 3 to 6 m change with preserved 0.9 correlation across the split. Each includes the common offset. No sensor condition is given to the estimator.

For a covariance C, use coefficients w = C⁻¹s / (sᵀ C⁻¹s) and calculate wᵀY. Thus wᵀs = 1. This gives minimum variance among linear estimators preserving the step under the assumed covariance and known split. The actual split is selected and the angular scale varies with distance. These are working assumptions without a guarantee of unbiasedness. A clock shift, prior offset, gradual drift or strongly changing viewing angle can invalidate the model.

## Comparison

Revisit the Gate902 station draws as development data only. Require exact reproduction of the earlier first-response outcomes before comparing estimates. Use 25 m lateral and vertical changes and 50 m lateral and vertical changes, with zero and 200 ms additional delay and all nine noise settings. The studies retain identical alert and control eligibility. Require an unambiguous direction, measured by a positive dot product, at most 5 m vector error and a response by two seconds. Report gains and losses on the same stations, together with error quantiles for the same released steps even when the direction is wrong. Do not select an estimator separately for individual examples.

A better estimator can reduce errors on existing releases only. It cannot improve the number of available optical tracks or detect previously missed changes. No new model replaces the frozen confirmation policy.

## Reproduce

```powershell
$r = "Results/Recognition/weather"
python -m unittest airwatch.test_precision_report airwatch.test_step_precision
python -m airwatch.precision_report --source "$r/Gate902" --publish "$r/Precision914Tables"
python -m airwatch.precision_report
```

Match each stored step release to the exposure clock, regenerate its preceding 18 packets and reproduce the original Linked error within 0.000001 m. The summary checks original detection counts against Gate902 and retains its seven-decimal error precision for paired decisions. Conditional errors exclude releases whose prehistory or noise-only control already fired. Level releases do not receive new vectors. The CLI checks the baseline archive, the new summary totals, all support counts and the table checksum.
