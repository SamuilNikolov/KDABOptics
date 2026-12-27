# Recovering motion from elapsed sample time

**An unknown constant clock offset is tolerable if we can measure the time between position samples.** On the 1,200 [matched forward shifts](AGE_CANCEL.md) the camera and motion classifier supported 727, including 515 estimates within 5 m. It flagged three unshifted controls. Substituting pulse timing for actual sample timing produced 819 control flags and just three supported estimates. Treating arrival or emission time as a position measurement time would invalidate this test.

[2,040 comparisons](metrics/pulse/relative_clock.csv) · [Frozen logistic model and cutoffs](metrics/pulse/relative_clock.json)

[Second counter, common failures and runnable replay](COUNTER_CLOCK.md)

This is a synthetic **instrumentation requirement**. We added a simulated measurement channel to archived observations. Its availability on the intended research feed remains unverified. The [untimed result](AGE_CANCEL.md) still applies without it. No operational defaults change.

## Comparing the six estimators

The test uses 0.9 s extra age and a simultaneous constant forward displacement equal to the distance traveled in the preceding 0.9 s. All signed estimators here report a candidate change. They do not certify a lower bound. Support requires a verified first candidate in the true direction while the current displacement exceeds 10 m, and no candidate on that condition's paired control. All histories stay in the denominator. Error averages include only supported first results.

| Screen under nominal timing | Control hits / 1,200 | Supported / 1,200 | Also within 5 m | Conditional MAE |
|---|---:|---:|---:|---:|
| Motion on linked reports | 3 | 850 | 576 | 4.20 m |
| Optical residual alone | 4 | 38 | 0 | 57.65 m |
| Require both, one increment | 1 | 432 | 290 | 4.26 m |
| Require both, two before and after | 0 | 464 | 211 | 9.83 m |
| Logistic, one increment | 3 | 727 | 515 | 4.00 m |
| Logistic, two before and after | 0 | 392 | 90 | 16.29 m |

The one-increment logistic rule gained 24.58 percentage points of support (paired SE 1.32) over requiring both standardized scores to exceed a common threshold. Motion alone on already linked positions recovered more shifts. Optical agreement did not improve raw sensitivity. All variants share the same association gate. The optical change also uses the report and its clock, so the two scores share errors. An optical match cannot establish clock integrity.

The one-increment motion estimate is observed along-track progress minus mean reported speed times elapsed sample time. The image estimate differences the two projected position residuals and corrects for the change in age. The small acceleration term assumes a nominal 250 ms baseline age. The four-observation rule compares the means either side of a candidate split. A change on the newest observation can produce half the true step. Gaps outside 0.25–4.5 s, changes of link, missing timestamps, weak ray projections and sharp turns prevent a comparison. Backward sample times down to −2.5 s are allowed because newly delivered states may be older.

## One timing source can fail

The primary clock has a random origin within ±2 s. The nominal setting adds 50 ms Gaussian noise clipped at three standard deviations and rounds to 100 ms. The counts below describe the same 1,200 forward histories and controls using the frozen one-increment logistic rule.

| Timing input | Controls flagged | Supported | Also within 5 m |
|---|---:|---:|---:|
| 20 ms noise, 10 ms ticks | 2 | 752 | 636 |
| Nominal | 3 | 727 | 515 |
| Nominal with 30% missing tags | 0 | 353 | 247 |
| 150 ms noise, 250 ms ticks | 128 | 565 | 234 |
| Random ±450 ms offset step | 89 | 644 | 379 |
| Random ±900 ms offset step | 762 | 160 | 107 |
| −900 ms clock step at the age change | 739 | 121 | 0 |
| Nominal tag on emission time | 819 | 3 | 0 |

A conservative cutoff calibrated on severe faults gave zero supported shifts on the nominal cancellation case. Tightening the threshold alone loses most of the benefit. The CSV also includes 2% timing drift, off-center events, reverse shifts, reference failures and position/velocity timing mismatch. The subset named `aligned` denotes the simultaneous 0.9 s age case. The clock named `aligned` separately denotes a synchronized clock fault.

## Training and uncertainty

The 20-feature logistic regression uses magnitudes, agreement, speed changes, spacing, scatter and optical scale. It uses no absolute times, identity, true position, condition ID or simulated onset. It trains on 91,567 qualifying windows (54,060 positive) from the first half of development seeds in the [small](FIRST_CALIBRATION.md) and [broader age](BLIND_BAND.md) panels. Training includes nominal, coarse and 450 ms steps. The second half supplies 420 clip-seed groups for calibration. Each method uses the finite-sample 98th percentile of the **largest unshifted score** across nine scenarios per group. Nominal calibration uses only standard timing. Mixed takes maxima over the three training conditions, and faults adds 900 ms random steps.

Four held panels each contain 120 timing seeds × ten reused synthetic clips × nine scenarios × three arms = 32,400 histories of up to 16 simulated seconds. The [changing shifts](BLIND_DIRECTION.md) and cancellation panels are excluded from training and calibration. This exploratory analysis reuses previously studied scenes. Uncertainty uses ten blocks of twelve complete seeds within each panel. The paired comparison is against the one-increment joint threshold in the same cell. The two direction rows share controls. The `control_groups` column always counts across the full nine-case group.

## Replay

Use the four archives above plus CancelFit and the local synthetic optical cache. The simulator checks reconstructed position against every linked row before attaching clock data. The fitting and scoring interface sees measured tag differences. Choose new output paths or omit training to use the published model.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.relative_trials "$r/Cadence836" "$d" --until $until
python -m airwatch.relative_results "$d" "$d/relative_clock.csv" --train --model "$d/relative_clock.json"
python -m unittest airwatch.test_relative_clock
```

On 27 December 2026, timing reconstruction ran from 03:59:30 to 04:01:19 UTC (1 min 49 s from writer creation to last archive). Scoring finished at 04:02:29 UTC. These are wall times, separate from simulated flight durations.
