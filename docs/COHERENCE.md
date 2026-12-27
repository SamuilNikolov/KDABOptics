# KD-301 and KD-302 · first-response screen

[Held-out confirmation on 123 paired timing blocks](COHERENCE_FINAL.md)

[Full exploratory comparison](COHERENCE_EXPLORE.md) · [First 180 exploratory timing draws](COHERENCE_PILOT.md) · [Controlled viewing geometry](GEOMETRY_CONTROL.md) · [Research tickets](TICKETS.md)

## Evaluation plan

Does a camera-supported displacement still warrant review after allowing for a jump in the age of a 1 Hz position report? An unobserved time error Δt changes the along-track location by roughly speed × Δt. At 60 m/s a 0.5 s jump can resemble 30 m of displacement. Removing that delay can create the opposite sign. The camera can reveal disagreement with the feed without identifying the cause.

Use the [previous first-response experiment](FORWARD_FINAL.md) with fresh paired timing draws. Retain the same camera observations, path gate, opaque-key join, 15% independent loss mechanisms and 16 s observation cutoff. The camera is simulated and reused across timing draws. Report the first decision and the last accepted update within 3.5 s of that decision. Never retrospectively move the split. Keep the raw estimate fixed for the screening comparison.

- Fit on batches 0–71. Calibrate on 72–179. Both use 14 C172P, DA42 and B739 views with different timing draws. Exclude the final three stress profiles from fitting and calibration.
- Explore on batches 180–1079. Reserve 1080 onward for confirmation after freezing the comparison. These use ten different DA62 and A320neo views. This tests new timing draws on reused imagery. The original image clips have been studied before.
- Rotate 10, 15, 20, 25, 40 and 60 m shifts and three offsets per 18-batch block. The zero, forward and backward arms share timing, camera, position noise and faults. Repeated controls are paired comparisons.
- Compare the original response, a 0.65 s speed-scaled allowance and a learned screen. Neither timestamps of injected faults, identities, case names, shift sizes, correctness flags nor future observations can enter these scores. The allowance is a stress assumption, not a guarantee about live reports.
- Count every released unshifted response as a false control, even with a wrong link. A successful shifted response requires a silent matched control, a verified link, no pre-onset response and the correct direction. Also count estimates within 5 m. Include all misses in denominators. Keep signs separate and compare paired differences by timing batch.
- Stress profiles add clearance of 0.10–0.65 s of hidden state age, onset of 0.75–1.30 s of age and clearance coupled with a signed 1–3 m/s velocity change. State age is a first-order position perturbation using local velocity. These are simulated faults, not live network measurements.

## Running locally

Supply the existing Cadence836 optical cache and a fresh results directory. Choose an absolute, timezone-aware deadline no more than three hours ahead. The terminal accepts the following PowerShell commands from the project root with research dependencies installed.

```powershell
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString('o')
python -B -m airwatch.coherence_run Results/Recognition/weather/Cadence836 Results/Recognition/weather/screen --until $until
```

Add `--limit 1` for a smoke test. Resume with the same deadline and unchanged source. Place a file called `STOP` in the output directory or its parent to end before the next case. A writer lock, atomic checkpoints, 480 MiB batch storage threshold and 12 GiB free-space floor bound local work. Checkpoints contain aggregate event summaries used for analysis. They remain local. No live detector behavior changes.

## Prespecified comparisons

[Screening code](../airwatch/coherence.py) · [Paired report](../airwatch/coherence_report.py)

All five methods start from the same camera-supported candidate. The report-only score tests the incremental value of the camera features after this gate. It is not a camera-free detector. First and revised decisions are separate evaluations. A later abstention cannot undo an alert that has already been sent.

| Rule | Reason for retaining a response |
|---|---|
| original | Any original response |
| bound | Magnitude exceeds speed × 0.65 s |
| seconds | Absolute displacement divided by speed exceeds an empirical threshold |
| report | Logistic ranking with absolute step, equivalent seconds, estimated uncertainty, gap and delivery age changes, speed changes and cadence noise |
| fusion | Same ranking with optical residuals on both sides, their agreement with the step, transverse geometry, coverage and camera-derived speed evidence |

The two linear models use balanced class weights and a fixed L2 penalty of 0.005. Positive examples are correctly signed, verified shifted candidates after onset. Negative examples are active controls. Timing and optical features are sign-symmetric under reversal of the residuals. The scores are rankings, not probabilities. For each of the three empirical rules, choose the most conservative cutoff across the original 13 profiles, allowing at most floor(0.01 × number of controls) releases per calibration profile. Score ties abstain. This budget is a calibration choice, not an assurance on unseen scenarios.

Each cell is conditional on the specified case and direction, with a denominator of ten views per timing batch. The false column counts released controls, retained counts correctly signed and linked shifts after onset independent of their control, paired additionally requires control silence, and within5 additionally requires at most 5 m absolute error. Paired differences use the original response as baseline. Standard errors use differences of complete 18-batch block means, conditional on the fixed cameras and fitted rules. These are not confidence intervals for other sites or aircraft.

```powershell
python -B -m airwatch.coherence_report Results/Recognition/weather/screen Results/explore.csv --end 360
```

The exclusive end must be a completed 18-batch boundary. The default report starts at batch 180 and cannot read beyond 1079. Use a fresh destination. Confirmation requires the separate `--blind` flag and starts at 1080.

Primary confirmation uses every complete reserved block before the deadline. Compare fusion with the original rule on shared-delay controls and retention of forward and backward shifts under a new API delay, at first response. Report all five methods, both horizons and all stress profiles even if confirmation fails. If no reserved block completes, label the findings exploratory. No re-selection of the primary score on exploratory results.

## Supplemental paired camera comparison

[Incremental evidence audit](../airwatch/coherence_camera.py) uses the frozen `report` and `fusion` screens. Each uses the same 1% calibration target with its own fitted cutoff. For an active candidate, release and abstention are mutually exclusive. A history with no camera-supported response is counted as absent, separately from abstention. These three counts sum to all histories. Control releases are undesirable. Correct paired shifts are desirable. A change to one does not guarantee improvement in the other.

The output counts histories selected only by fusion and only by the report score for each metric. Their difference gives the paired effect. Divide it by the full number of histories in the stratum, including misses. Uncertainty uses the sample standard deviation across complete 18-batch paired differences divided by the square root of the block count. Leave it blank for a single block. The six size rows and three geometry rows each partition the same histories. Do not sum the two partitions together.

Geometry groups use nominal synthetic velocity projected perpendicular to the viewing direction, divided by speed. Compute the median fraction over seconds 4 through 9.75 of each view at 0.25 s intervals. Use this only for analysis so that even missed detections receive an assignment. The ten test views span unusually little transverse motion.

| Median transverse fraction | Views | Approximate speed |
|---|---|---:|
| Below 10% | 2 A320neo landings | 69 m/s |
| 10% to below 15% | 2 A320neo departures | 65 m/s |
| 15% or more | 6 DA62 departures and landings | 33–37 m/s |

There are no broadside controls in these recordings. Direction, aircraft, phase and speed vary alongside geometry, so a contrast between groups does not isolate a causal effect of camera angle.

```powershell
python -B -m airwatch.coherence_camera Results/Recognition/weather/screen Results/Recognition/weather/Cadence836 Results/camera.csv --end 360
python -B -m unittest airwatch.test_coherence_camera
```

Use the same exclusive end and split as the main report. For confirmation append `--blind` and use a completed boundary above 1080.

### Calibration reproducibility

Before examining exploratory outcomes, we found that batched dot products could change a tied score by about 10⁻¹⁶ when the control was evaluated alongside its two shifted copies. That released 16 rather than 15 controls in the worst calibration case for first-response fusion and revised report scoring. Explicit per-row summation restored bitwise equality between isolated and paired scoring. The worst profile now releases 15/1,512 controls for all three calibrated rules at both horizons. The features, candidate gate, loss, target and decision rule are unchanged.

## Hidden-age sensitivity

Use the separate [age allowance sweep](../airwatch/coherence_envelope.py) only on exploratory timing draws. It refuses incomplete blocks or any confirmation data. At the first camera-supported response, compute the remaining discrepancy in metres after subtracting speed × allowed age and a multiple of the original reported uncertainty from the absolute raw displacement. Clip negative results to zero and abstain at zero. Keep the original signed estimate for evaluating accuracy.

For example, a 30 m change with constant 60 m/s motion can be explained by 0.5 s of hidden age change in either direction. If a position jumps forward by 45 m, the age change is bounded by 0.5 s and the error allowance is 3.92 m, that leaves 11.08 m unexplained under these assumptions. These allowances are hypotheses. The 1.96 multiplier is a sensitivity test, with no coverage guarantee after triggering or under misspecified timing errors.

The grid uses 0, 0.25, 0.50, 0.65, 0.80, 1.00, 1.30 and 1.50 s with uncertainty factors 0 and 1.96. Count false controls, paired successes and paired successes within 5 m for each size separately and overall. All differences refer to zero age with no additional uncertainty allowance. A stricter gate may improve paired success by silencing a control, even as it reduces the number of shifted responses released.

```powershell
python -B -m airwatch.coherence_envelope Results/Recognition/weather/screen Results/allowances.csv --end 360
```
