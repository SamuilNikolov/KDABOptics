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

## What the analytical replay resolved

The [verified clock tables](metrics/clock_845/summary.csv) cover 57,600 comparisons. At 3 m report noise over 30 seconds, the synchronized assumption flagged a spatial discrepancy for 133 of 320 pure 200 ms shifts. Permitting ±250 ms reduced that count to zero. Only 17 intervals excluded zero timing error, all with the correct sign. In 263 cases the entire time domain remained plausible. At 0.5 m and 6 m noise the signed timing counts were 97 and four respectively.

| Applied change | Paired spatial responses with ±250 ms | Full vectors released | Released vectors within 5 m |
|---|---:|---:|---:|
| None | 0 | 38 | 5 |
| 10 m along flight direction | 23 | 38 | 5 |
| 10 m up | 307 | 38 | 5 |
| 25 m north | 315 | 39 | 6 |
| 25 m north plus 200 ms | 307 | 35 | 4 |
| 150 m along changing sightline | 0 | 42 | No constant target |

Every row uses all 320 stations at 3 m noise and 30 seconds. Allowing for timing reduced along-flight detections from 125 to 23. The 10 m up case had a median absolute vertical error of 0.93 m among just 38 released vectors, yet median 3D error was 17.34 m there. Estimating one component accurately does not establish full spatial accuracy.

The permitted domain matters. A 450 ms timing error alone produced 133 spatial responses. Conversely, a 2 m/s lateral drift with zero clock error yielded 37 timing intervals excluding zero. This fit assumes a constant translation. A changing discrepancy can look like a timing error even when the model passes its scatter check.

## Reproduction

From the project root with the local research dependencies available, run the following commands in sequence. The campaign can resume the same plan after a bounded stop. Use a new destination for publishing results.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.clock_campaign "$r/Clock845" --repeats 8 --until $until
python -m airwatch.clock_report "$r/Clock845"
python -m airwatch.clock_report "$r/Clock845" --publish "$r/Clock845Tables"
python -m airwatch.check_clock
```

## Using the timing check with local events

The [arrival queue](DELIVERY.md) accepts normalized reports, optical frames and ticks in arrival order. The following example uses the [16-second A320neo squall recording](DISPLACEMENT.md), with a 25 m north and 10 m up change in the simulated report from 4 to 12 s. Keep the same local research environment and use a new events filename.

```powershell
python -m airwatch.delivery_replay "$r/SingleOffset835" --profile prompt --seed 0 --output "$r/prompt-clock.jsonl"
python -m airwatch.clock_stream --events "$r/prompt-clock.jsonl" --id S04 --report-hz 5 --hold-ms 250 --duration 6 --sigma 3 --bound 0.25
```

Omit `--events` to read JSONL on standard input. The command writes one result per released target packet to standard output and arrival counts to standard error. A late packet dropped by the queue never enters the estimator. `--hold-ms` controls the wait for a late measurement, while `--bound` is the possible mismatch between the report and exposure **timestamps** in seconds. Increasing the wait cannot repair a wrong timestamp.

A newly locked target needs consecutive successful two-second camera fits, one per packet. An invalid position, an interrupted link, a moving camera origin, an epoch or track change, or more than 1.5 nominal packet periods between reports restarts accumulation. The sample span must match the requested duration within half a packet period and include at least 12 reports spanning three seconds. Each output includes the report time and decision time. At EOF pending incomplete windows never gain new optical measurements. Check `simulated_flush` for results released by simulated clock advancement.

* `partial` allows a position test and timing interval. A `conditional` result additionally supplies an estimated constant ENU vector and two uncertainty diagnostics.
* `inconsistent` means that a single translation and clock shift fit poorly. It does not imply agreement. Other non-measurement states, including warmup, are also abstentions.
* `position_response` is the spatial comparison after allowing for timing. `excludes_zero` tests time after allowing for position. Neither field attributes a failure to a particular device or proves interference.

On the local prompt replay, the CLI reproduced the in-memory results for all 80 target packets. Ten windows responded to the spatial discrepancy. Their first result was available at 11.30 s, **7.30 s after onset**, and its timing interval spanned the entire ±250 ms domain. No full vector was released. Another 29 windows had excessive scatter, including windows across transitions. The remainder lacked a complete fit. With the bursty delivery scenario, 250 ms holdback gave no decisions and 800 ms restored the ten responses. The slow scenario still gave none at 800 ms. These figures describe one demonstration with exact baseline reports. Use the [shorter step check](REPORT_STEPS.md) for abrupt onset. The longer fit examines whether a sustained difference can be explained by clock misalignment.

## Fixed endpoint on recorded imagery

The recorded development study uses the same 24 frozen synthetic optical tracks and 12 correlated 3 m report noise draws as the 5 Hz cadence benchmark. Report changes begin at 7 s. Cases include an unchanged control, a 200 ms delay, 25 m east, 25 m north, 10 m up, 200 ms delay plus 25 m north, 10 and 25 m lateral changes, 150 m radial and 2 m/s lateral drift. Signs of spatial changes alternate across draws. The report is always behind the exposure in the two delayed cases. Correspondence can be lost after a change.

The fixed evaluation packet is zero-based index 73, about 14.64 s into the recording. This leaves time for one second of additional optical support. Compare four- and six-second windows with timing fixed and with ±250 ms allowed. This experiment uses exposure time without additional transport delay. The decision timestamp is relative to clip start. The scorer never replaces the chosen packet with a later success. It checks the reference identity of every optical observation in every contributing fit after inference.

The resulting 11,520 comparisons are grouped by aircraft, phase and simulated weather. `unavailable` includes warmup and contested links. `wrong` and `unknown` count failed attribution. `rejected` covers verified windows without an acceptable fit. These categories and `valid` partition all opportunities. `raw` includes unsupported responses, `confirmed` requires verified support, and `paired` also requires an available, verified and quiet control. Vector error compares against the constant spatial component only, excluding elapsed motion in a delayed report. No constant vector accuracy is reported for lateral, radial or ramp cases that follow the changing sightline.

```powershell
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.recorded_clock_campaign "$r/Cadence836" "$r/RecordedClock846" --repeats 12 --until $until
python -m airwatch.recorded_clock_report "$r/Cadence836" "$r/RecordedClock846" --publish "$r/RecordedClock846Tables"
python -m airwatch.check_recorded_clock
```

### Results from synthetic images

The [verified fixed-endpoint replay](metrics/recorded_clock_846/summary.csv) used a ±250 ms timing allowance for the comparisons below. Every row has 288 opportunities. All cases had a median decision time of about 15.65 s after recording began. This is a fixed evaluation time, so it cannot measure the earliest possible detection.

| Change | Valid 4 s | Paired responses 4 s | Valid 6 s | Paired responses 6 s |
|---|---:|---:|---:|---:|
| Unchanged | 237 | 0 | 220 | 0 |
| 200 ms delay | 229 | 0 | 219 | 0 |
| 10 m up | 223 | 166 | 211 | 185 |
| 10 m lateral | 218 | 106 | 199 | 125 |
| 25 m lateral | 202 | 192 | 170 | 159 |
| 25 m north | 202 | 192 | 179 | 168 |
| 25 m north and 200 ms delay | 202 | 192 | 177 | 166 |
| 150 m radial | 237 | 0 | 223 | 0 |

The longer window helped the smaller vertical and lateral shifts. It required longer continuous support and lost opportunities for larger changes. The 4 s northward test had 214 raw responses. Twelve lacked verified correspondence, and ten more lacked a valid quiet control. The remaining 192 paired responses represent 30/48 heavy, 79/120 reserve light and 83/120 reserve squall cases. These sets differ in aircraft composition and reuse recordings.

No valid fit narrowed the ±250 ms time interval or released a full position vector under this timing allowance. A detected spatial difference alone cannot tell us the clock error or the complete displacement. Neither the unchanged nor the pure delay case produced any raw spatial response.
