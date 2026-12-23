# Can errors along the flight path explain the precision loss?

In the [18-sample comparison](NOISE_RESULTS.md), covariance weighting helped in fast noise and lost 351 successes to the original estimator in the combined setting without added delay. Position errors from sampling-time jitter tend to lie along the aircraft's direction of motion. A model assuming the same covariance in every direction can confuse this effect with uncorrelated position noise. The next development comparison retains every earlier release. It only revisits the measured step vector.

## Hypotheses and estimates

Use exactly the 18 samples available at release and the same trajectory split as before. Estimate a local velocity by fitting a quadratic with a step to the reported positions. Use its derivative at the center of the interval as a working direction. Remove the fitted design by orthogonal projection from both the data and each working covariance. This leaves 14 time coordinates. For a fixed direction, evaluate the restricted Gaussian score using all three spatial residual columns, or remove the along-motion contribution to use only the remaining two. The estimated direction is data dependent. These are relative scores without a calibrated probability interpretation.

Keep the eight [report covariance models](NOISE_FIT.md). Give each of them a second alternative with independent sampling jitter of 50 ms standard deviation along the estimated path. It adds (0.05 × speed)² to each diagonal element of the along-motion covariance before projection. Weight the 16 alternatives using equal priors and their likelihoods. This model cannot independently estimate a constant clock offset or assign cause to timing noise.

* **Cross** weights the earlier aligned optical vectors with the two transverse report coordinates only. Fall back to all coordinates if fitted speed is below 5 m/s.
* **Marginal** uses all coordinates with both jitter alternatives. Use their summed weights on the original optical vectors.
* **Projected** also includes a diagonal jitter term in the optical fit for the second alternative. Resolve the viewing plane into the projected motion direction and its perpendicular. Add variance along the projection only. Approximate this direction and projected speed at the middle of the window.
* **Persistent** also includes a possible slowly varying angular error under the second alternative. Assume 0.05° scale and correlation 0.94 per 200 ms in both optical axes, on top of the existing 0.02° white and 2 m common terms. This coupling is a sensitivity assumption.
* **Guard** blends the previous aligned estimate with the original Linked estimate using the fitted weight of the jitter alternatives. It tests whether retaining the older method when timing appears irregular would help. It does not change eligibility.

Use the same Gate902 development stations, two delay conditions, nine measurement settings, directions and magnitudes as [Precision914](STEP_PRECISION.md). Include the original Linked and the earlier aligned weighted fit as exact references. Require the same baseline outcomes, controls and counts. Show gains and losses versus each. Both the selection of alternative models and their evaluation are exploratory. Later data cannot turn these measurements into a prospective test.

## Reproduction

With the original 680 local receipts under `Results/Recognition/weather/Gate902`, run the following with a new output path. The second command verifies the published summaries without needing local receipts. It checks both earlier references, coverage, matched gains and losses, error quantiles and weight ranges.

```powershell
python -m airwatch.motion_fit_report --source Results/Recognition/weather/Gate902 --publish Results/Motion916
python -m airwatch.motion_fit_report
```
