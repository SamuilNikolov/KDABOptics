# Can we distinguish a 25 m shift from stale data at 1 Hz?

**Preserve the position update time.** With realistic variation around a receiver epoch and a visible cache delay, the motion model found the correct direction in **652/768** synthetic KDAB trials. Of these, **533/768** were within 5 m and **415/768** had camera support. Of the camera-supported estimates, 336 were within 5 m. Hiding the change in cache age caused **153/384** false indications. Even the camera-supported rule then produced **109/384**. A time error can fool both measurements.

[Try the replay](#reproduce-two-approaches) · [Timing model](EPOCH_PLAN.md) · [Short trials](metrics/epoch_931/summary.csv) · [Long controls](metrics/epoch_931/endurance.csv) · [Bias checks](metrics/epoch_followup/short.csv) · [Speed experiment](metrics/epoch_followup/drift.csv)

![One-hertz replay results and longer speed-change analysis](metrics/epoch_931.png)

## Reproduce two approaches

From the repository root in the [Airwatch environment](RECOGNITION.md), run the following with an unused export filename. The example files contain synthetic bearings and normalized reports, with no need for Unreal, receiver hardware, private recordings, or model weights.

```sh
python -m airwatch.epoch_demo
python -m airwatch.epoch_demo --clip airbus --case hidden --export hidden.jsonl
python -m airwatch.epoch_bias --id DEMO --events hidden.jsonl
python -m airwatch.epoch_demo --benchmark 30
```

The A320neo in light rain and DA62 in heavy rain are selected landing replays. Each compares the same camera observations against five versions of the feed. The cases illustrate successes, a miss and a false indication. The CLI reports the first candidate surviving the velocity-bias comparison.

| Scenario | Actual change | A320neo estimate | DA62 estimate | Interpretation |
|---|---:|---:|---:|---|
| clean | 0 m | Quiet | Quiet | Age increase preserved |
| shift | +25 m | +27.10 m | +25.69 m | Image support, clock ambiguity remains |
| hidden | 0 m | −29.13 m | −18.51 m | Unreported delay looks like a backward shift |
| cancellation | +25 m | Quiet | Quiet | Hidden age cancels enough of the forward movement to miss it |
| combined | −25 m | −54.12 m | −43.50 m | Direction survives, size is substantially overstated |

The first supported positive difference arrived after 2.92 s for the Airbus and 2.57 s for the Diamond. The samples are from seeds 519 and 521. A local single-threaded numerical run of 300 preloaded 16 s streams took a median 12.69 ms per stream and 20.96 ms at the 95th percentile. This measures the comparator on one laptop. Rendering, video analysis, networking, JSON decoding and waiting for new positions are excluded.

## How we represent a timestamp

Three times matter. A receiver gets a new position, an upstream service generates a snapshot, and the local application receives that snapshot. An update for some other field can make a stale position appear current. The [readsb format](https://github.com/wiedehopf/readsb/blob/dev/README-json.md) gives position age separately as `seen_pos`. The [Chicago ground-system study](https://arxiv.org/pdf/2008.06352) found signed timing errors in both directions on selected tracks. We used that work to choose a sensitivity range. We have no measured KDAB latency distribution.

The [frozen replay design](EPOCH_PLAN.md) gives each history a shared phase of up to ±55 ms, 85 ms standard deviation of correlated jitter, 100 ms age quantization and a 320–550 ms increase in cache age. The receiver has no access to the true state time. Network delivery adds a 350 ms median base delay with spikes and 15% packet loss. Each aircraft has only one scheduled fix per second. The prior [100 ms time-bucket study](SPARSE_RESULTS.md) assumed an independent interval enclosing the represented state. The present experiments allow uncertainty even after the receiver's position-update age is known.

The model integrates velocity between received updates. It looks for a discontinuity in the remaining along-track motion over up to 12 positions, accounting for correlated position errors, jitter, shared clock offset and velocity error. It compares a jump against a ramp, then asks if a change in timing could still explain it. It never substitutes extrapolated samples for missing reports. The optional camera comparison requires a consistent linked track and a median projected offset over 2 m in the proposed direction. This uses the same reported position and velocity as the motion test. The two scores are statistically dependent.

## Matched 16 s results

The main comparison uses 24 existing simulated camera clips with 16 new delivery histories per clip, 384 for each direction. Every shifted replay has a clean counterpart with the same clock and errors. Score the first delivered indication before clip end. Credit requires the right sign, no early response, a silent control and, for optical tests, a retrospectively verified track. Each percentage uses all scheduled cases including misses. Controls count once for each history. A stricter test can score more signed hits if it stops false alerts on matched controls.

| Rule with cache age reported | Correct sign / 768 | Within 5 m / 768 | False controls / 384 |
|---|---:|---:|---:|
| Earlier nominal-time velocity rule | 562 | 389 | 64 |
| Earlier independent 600 ms allowance | 65 | 38 | 0 |
| Earlier camera and boundary test | 4 | 4 | 0 |
| More sensitive score, 3.6 | 711 | 547 | 2 |
| Correlated timing score, 4.4 | 662 | 515 | 0 |
| Stricter score, 5.1 | 576 | 446 | 0 |
| Motion step with ramp check | 652 | 533 | 0 |
| Same decision with optional later size update | 652 | 545 | 0 |
| Step with camera support | 415 | 336 | 0 |
| Step beyond ±600 ms clock allowance | 202 | 167 | 0 |
| Beyond clock allowance and image-supported | 114 | 93 | 0 |

The motion step found 328/384 forward and 324/384 backward shifts. Among successful detections, forward and backward median delays were 3.57 and 3.48 s, with median absolute errors of 2.43 and 2.52 m. The later size update used up to four more seconds of evidence at the same inferred onset. Its median delays were 5.85 and 5.75 s. The more sensitive rule found 711 signs, but produced 19 false episodes in the long ordinary receiver control, compared with one for the step rule.

| Airframe | Opportunities | Motion sign | Within 5 m | Camera-supported sign |
|---|---:|---:|---:|---:|
| A320neo | 128 | 86 | 63 | 61 |
| B737-900 | 128 | 81 | 51 | 67 |
| C172P | 128 | 118 | 110 | 87 |
| DA42 | 192 | 186 | 161 | 103 |
| DA62 | 192 | 181 | 148 | 97 |

Higher speed converts the same time error into more distance. Weather, geometry and flight phase also differ by aircraft. These numbers cannot isolate an airframe effect. Six separate straight analytical crossings yielded 164/192 correct motion signs, all with image support. Broadside geometry makes an along-track shift more visible than looking nearly down the runway.

| Other 25 m conditions, same step rule | Correct sign / 768 | Within 5 m / 768 | False controls / 384 |
|---|---:|---:|---:|
| Steady cache age | 614 | 503 | 0 |
| Gradual cache increase | 619 | 504 | 0 |
| Age quantized to 500 ms | 629 | 434 | 2 |
| Independently delayed velocity | 591 | 472 | 0 |
| Two-second outage at onset | 388 | 314 | 0 |
| Doubled measurement noise | 473 | 313 | 9 |
| Speed biased by +4 m/s | 506 | 278 | 20 |
| Age increase omitted | 247 | 16 | 153 |

With the hidden age change the conservative clock rule rejected all 384 clean cases, but of its 332 correct directions only one was forward and only six estimates were within 5 m. Never treat a surviving direction as a precise range measurement. A 50 m/s aircraft travels 25 m in half a second. A constant-speed trajectory can produce identical observations under both hypotheses.

## Sustained errors

The [long replay](ENDURANCE_PLAN.md) used 49.07 scheduled hours per condition across five complete simulated circuit types and three straight paths. It groups activations separated by at most ten seconds into one episode. No position change was injected. For the ordinary condition, 85,091 positions were eligible among 176,640 scheduled. Episodes per hour use all scheduled time, including gaps. No visual evidence is assumed for these long controls.

| Condition | Step episodes | Episodes/hour | Beyond clock allowance |
|---|---:|---:|---:|
| Receiver age preserved | 1 | 0.020 | 0 |
| Age quantized to 500 ms | 3 | 0.061 | 0 |
| Held positions | 1 | 0.020 | 0 |
| Doubled noise, default settings | 169 | 3.444 | 24 |
| Same noise with matching declared scales | 1 | 0.020 | 0 |
| Repeated +4 m/s velocity errors | 646 | 13.166 | 25 |
| Repeated hidden age changes | 1,085 | 22.113 | 4 |

The [follow-up](BIAS_PLAN.md) allows a velocity bias to predate, start inside or end inside the observed window. On another 24.53 hours per condition, false episodes during biased speed fell from **314 to 11**, reaching zero with the clock screen. With unreported age changes the bias check alone still gave 473 episodes. With ordinary cache delivery it retained 620/768 signed detections and 493 within 5 m, compared with 662 and 521 on those same histories before this extra check. In the short biased-speed cases it reduced false indications from 22 to three. [Long results](metrics/epoch_followup/long.csv) and [short results](metrics/epoch_followup/short.csv) include threshold sensitivity. These are controlled exposures to simulated faults, without a prediction of field failure rates.

## Can a longer observation resolve an uncertain clock?

For a stable segment, a fixed distance error contributes the same metres even as speed changes. A fixed time delay contributes a distance proportional to speed. The [speed experiment](SPEED_PLAN.md) fits both terms using projected optical measurements. The [drift challenge](AFFINE_PLAN.md) also admits different timing offsets at the first and final observations, varying linearly in between. The estimator computes an interval over feasible offsets. It can abstain even when the best fit has a nonzero displacement.

These are separate analytical camera trials with an already established identity and a known stable segment. They use 64 draws per airframe and phase. There is no onset search or visual recognition in this experiment. The hypothetical camera 750 m west and 900 m north of MicaPlex is a separate single viewpoint. It is not a proposed installation location. Visibility, access and calibration remain untested.

| 48 s segment with increasing delay | Correct sign / 1,280 | Within 5 m / 1,280 | False controls / 640 |
|---|---:|---:|---:|
| MicaPlex, fixed lag model | 560 | 148 | 5 |
| MicaPlex, drift model | 556 | 227 | 0 |
| Offset view, fixed lag model | 1,038 | 413 | 77 |
| Offset view, drift model | 1,068 | 717 | 0 |

From MicaPlex the drift model identified only 75 forward shifts and 481 backward shifts. At the second viewpoint it found 474 forward and 594 backward. For actually constant lag the more flexible model lost sensitivity at the second site, falling from 1,204 to 1,105 signs. The [full comparison](metrics/epoch_followup/drift.csv) covers 12, 24 and 48 seconds. Viewpoint, the direction of timing error and the assumption that the clock is stable all matter.

## Run on normalized records

Feed [mixed JSON lines](FRESHNESS_RESULTS.md#run-the-1-hz-comparison) with exposure, position, snapshot, velocity and arrival times in seconds on a common clock. Supply `position_t` for a receiver position epoch or `seen_pos` in seconds before snapshot `t`. Use one field. Do not use `seen` or the poll time. Missing timing suppresses the comparison. An optional `velocity_t` more than 500 ms from the position epoch disables the velocity comparison. The normalized adapter expects a WGS84 ellipsoid height in metres and ENU velocity in m/s or true track, ground speed and vertical speed. It does not ingest whole raw readsb files. Reject stale timing or mismatched coordinate systems upstream.

```sh
python -m airwatch.epoch_shift --id DEMO --events hidden.jsonl
python -m airwatch.epoch_bias --id DEMO --events hidden.jsonl --timing-sigma-ms 90 --clock-step-ms 600
```

* `alert` remains the original transverse camera rule. `change` describes the selected candidate. `abrupt_step` is the new conditional motion result. `camera_support` also requires a linked image component. The score is a scan statistic, not a calibrated probability.
* The bias adapter adds `bias_checked`, `image_checked` and `guarded`. A `clock_ambiguous` finding means the receiver cannot exclude a clock step. `beyond_clock_budget` remains conditional on the configured budget and noise model. Neither finding identifies spoofing or jamming.
* `--timing-sigma-ms` describes ordinary report jitter. `--clock-step-ms` describes a possible larger discontinuity. Set `--position-sigma-m` and `--velocity-sigma-mps` from independent clean captures. Avoid shrinking the assumed noise to increase detections.
* For a supplied, continuously linked segment, use `python -m airwatch.speed_stream --id DEMO --track 1 --events segment.jsonl` with a real matching ID, track and file. Compare `profile.sign` with `profile.drifting_clock.sign`. Zero means unresolved. Segment fits can include up to 48 distinct positions. Start a separate stream for a new stable segment. The short demonstration clips contain a change and do not satisfy this stable-segment assumption.

**Rooftop priority.** Save raw receiver updates and the downstream API response together with local arrival times and camera exposure times. Compare position-specific ages against the direct receiver. Estimate jitter, cache changes and velocity quality on separate clean flights before scoring altered replays. Retain the unmodified inputs so the same scene can be replayed under alternative timing assumptions.

## Verification

The following audits rebuild every table from archived observations with standard Python. The tests, demo and plot use the Airwatch environment.

```sh
python -m airwatch.epoch_report
python -m airwatch.epoch_followup
python -m unittest airwatch.test_epoch_shift airwatch.test_speed_profile airwatch.test_epoch_demo
python -m airwatch.epoch_figure
```

To regenerate the full campaigns use new destination names and the original, separate Cadence836 recording cache.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.epoch_trials "$r/Cadence836" "$r/replay.gz"
python -m airwatch.epoch_endurance "$r/long.gz"
python -m airwatch.epoch_report --publish "$r/replay.gz" "$r/long.gz" "$r/table931"
python -m airwatch.bias_trials "$r/Cadence836" "$r/bias.gz"
python -m airwatch.speed_trials "$r/speed.gz"
python -m airwatch.speed_trials "$r/drift.gz" --drift
python -m airwatch.epoch_followup --publish "$r/bias.gz" "$r/speed.gz" "$r/drift.gz" "$r/table933"
python -m airwatch.epoch_demo --prepare "$r/Cadence836" "$r/examples"
```

The first archive contains 21,600 short scenarios and 1,792 long control histories. The second contains 11,520 short scenarios, 512 long control histories and two sets of 40,320 analytical evaluations. They reuse histories across thresholds, timing choices, directions and horizons. Counts do not represent independent flights.
