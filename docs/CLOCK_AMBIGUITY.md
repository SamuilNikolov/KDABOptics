# Can timing explain the apparent displacement?

Suppose an aircraft flies east at 50 m/s. A reported state 200 ms ahead of the exposure puts it 10 m farther east. On a straight segment with constant velocity, an eastward translation of 10 m produces exactly the same positions. More frames cannot separate these explanations. Changes in motion can help, provided they are resolved above measurement noise.

This analytical development experiment asks two separate questions.

1. Does permitting a constant spatial offset explain the observations better than a bounded time shift alone?
2. After allowing any constant spatial offset, can we still tell that the two streams are out of time?

A positive answer to one does not require a positive answer to the other. Both are conditional on the model and the assumed timing domain.

## What enters the fit

For one fixed camera, fit a local quadratic to two seconds of optical unit rays centered on each report timestamp. The derivative is projected onto the fitted tangent plane. The fit needs **one second of later video** and uses no report coordinates or reference aircraft states. For each sample, let B contain the two tangent axes, p the reported position relative to the camera, u the observed bearing and d the projection of p along u.

```text
B p ≈ B b + d B (du/dt) τ + error
```

Here b is a constant east, north, up translation and τ is a shared time shift. Positive τ means the report describes a later state. This is a first-order approximation. Curvature, derivative error and using reported depth as a scale can all affect the fit. Optical velocity is estimated independently, but its metric scale still depends on the report.

Whiten the two components per sample using correlated ENU report error, independent angular noise and a common two-axis alignment offset. For each candidate time shift, a least-squares projection removes the best constant translation. This leaves a quadratic cost in time. Minimize it on the permitted interval, also computing the cost if no translation is allowed. The square root of the cost improvement divided by the square root of residual scale gives the position score. A score of at least four triggers a position response unless normalized residual scatter exceeds four. Residual scale has a floor of one.

The timing interval includes shifts within nine residual scales of the minimum joint cost. Check whether it excludes zero, how much of the allowed domain it spans, and whether it includes the injected time. A flat profile admits every shift. **The minimizing shift alone can be meaningless**, especially at the boundary. The interval is a sensitivity diagnostic. Overlapping derivative windows and errors in the motion term are not fully represented by the covariance model. No field confidence level is asserted.

A full ENU estimate is conditional on three resolved axes, worst fixed-clock scale at most 50 m, translation excursion at most 10 m across the timing interval and acceptable scatter. It may still be wrong. Conditional estimates and responses are different outputs. A missing vector is an abstention even if a mismatch was detected.

## Paired protocol

Use five aircraft, eight [flight phases](PHASE_SENSITIVITY.md) and eight station draws per combination. The first four station draws overlap the earlier geometry study. All sensor errors are drawn afresh. The 320 stations share only five underlying simulated paths. This is development on analytical rays with continuous visibility, no occlusions or image recognition.

Draw angular noise of 0.02° per axis at 30 Hz and a shared 0.015° alignment offset. Simulate 5 Hz reports with per-axis standard deviations of 0.5, 3 and 6 m and correlation 0.9 over 200 ms. Reuse the same standardized noise within a station. Compare centered windows of 6, 14 and 30 s with both zero timing allowance and a ±250 ms allowance. Each window includes both endpoints. Longer windows can extend beyond the named phase. This evaluates established discrepancies, without an onset search or a response-latency claim.

Each setting includes unchanged positions, a 200 ms shift, a 450 ms shift outside the allowed budget, 10 m up, 25 m east, 25 m north, a constant 10 m along the station velocity, and 200 ms combined with 25 m north. Both signs alternate by station repeat. The two stress cases use 150 m along the changing sightline and 2 m/s lateral drift through zero at the station. Neither has a constant vector target. The evaluator withholds their vector error statistics even when a conditional estimate exists.

The 57,600 comparisons use common controls. `alerts` counts all position responses. `paired` additionally requires an unchanged counterpart with acceptable scatter and no response. `gained` and `lost` compare raw responses to the synchronized assumption on the same station. `excludes_zero` and `covers` count valid timing intervals excluding zero or containing the applied shift respectively. A zero-width timing budget is a fixed-clock assumption and cannot discover a clock shift. Evaluate these counts against all opportunities, including inconsistent fits. Error percentiles use only the recorded eligible denominator.

## Reproduction

From the project root with the local research dependencies available, run the following commands in sequence. The campaign can resume the same plan after a bounded stop. Use a new destination for publishing results.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.clock_campaign "$r/Clock845" --repeats 8 --until $until
python -m airwatch.clock_report "$r/Clock845"
python -m airwatch.clock_report "$r/Clock845" --publish "$r/Clock845Tables"
```
