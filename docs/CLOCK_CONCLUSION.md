# Fitting the clock can hide most of a simulated shift

**The final 1 Hz study ran 6,069 complete blocks.** All 480 rows from the frozen first 100 blocks reproduced exactly. On the same fresh-timestamp trials with ±40 m shifts, fitting both windows kept only **41.6%** of the displacement response on average. The initial-window fit preserved the injected response but frequently gave the wrong offset even on controls.

[All outcomes](metrics/flight_clock_final.csv) · [Matched response](metrics/flight_clock_matched.csv) · [Original design](FLIGHT_RESEARCH.md#does-fitting-the-clock-absorb-a-real-shift) · [Verification](../airwatch/clock_conclusion.py)

## What was repeated

Each block contains 24 saved KDAB optical views, five conditions and four displacement magnitudes. That makes 2,913,120 simulated draws. Each draw reuses a report schedule for the control and both signs, then applies all four timing fits. The evaluation split reuses ten views of four passages, A320neo and DA62 in arrival and departure. Additional timing draws narrow simulation variation on those views. They add no new aircraft or independent flights.

This is the earlier single-camera, tangent-projection study. It uses 1 Hz input with 15% independent loss, correlated report noise and a ±0.5 s initial offset. Positive is report ahead of vision. The threshold is 20 m. Neither the [independent timestamp experiment](EPOCH_WITNESS.md) nor [stereo zoom recovery](ZOOM_RECOVERY.md) supplies inputs to this run.

## Final rates versus the frozen start

For a like-for-like comparison, use only trials assigned to the 40 m magnitude, including controls. The original introductory table pooled controls over four magnitudes. Each cell below has 1,000 scheduled evaluation draws in the first snapshot and 60,690 in the final cumulative one. Each rate uses the scored denominator in its own arm. The final sample includes the first 100 blocks.

| Condition and timing fit | Scored controls, final | False, first → final | +40 m hit, first → final | −40 m hit, first → final |
|---|---:|---:|---:|---:|
| Fresh, zero adjustment | 59,517 | 33.0 → 32.1% | 84.5 → 86.2% | 82.6 → 81.7% |
| Fresh, initial | 58,430 | 39.4 → 38.1% | 79.7 → 80.7% | 80.9 → 81.2% |
| Fresh, both windows | 59,517 | 7.6 → 7.8% | 32.9 → 32.0% | 30.6 → 31.1% |
| New hidden age, zero adjustment | 59,568 | 52.8 → 52.8% | 51.3 → 50.0% | 95.9 → 97.2% |
| New hidden age, initial | 58,460 | 57.7 → 57.7% | 46.8 → 46.5% | 95.5 → 95.8% |
| New hidden age, both windows | 59,568 | 14.8 → 16.3% | 13.6 → 13.7% | 54.2 → 55.4% |

The whole-window fit observes the event while choosing the clock. On fresh data it gave a 7.40 m control MAE but 25.74 m and 26.08 m on positive and negative shifts. The initial fit gave 18.87 m in each arm. Wrong-track outcomes remain counted. For example, on fresh controls and positive and negative arms respectively there were 68, 68 and 68 wrong tracks with the initial fit versus 16, 246 and zero with both windows. The fresh whole-window negative arm scored 59,516 trials. Counts and per-scheduled-trial yields are included in the full CSV.

## How much displacement survives the fit?

Use only draws for which every fit produces a value for all three arms. For a shift magnitude d, compute the positive-arm estimate minus the negative-arm estimate, divided by 2d. This cancels a shared additive bias. A response of one means the fit passed through the injected difference. It does not imply a correct absolute position or a clean control. This paired diagnostic needs counterfactual arms, so it cannot serve as a live detector.

On 58,429 shared fresh draws at 40 m, both windows reduced control alerts from 22,282 to 4,615 versus the initial fit. They also reduced detections with **both signs correct on the same draw** from 36,147 to 5,785. Of the original successes, 30,368 were lost and only six previously unsuccessful draws became successes.

| Fresh magnitude | Shared draws | Both-window mean response | Below half | Range after omitting one passage |
|---|---:|---:|---:|---:|
| 10 m | 58,507 | 39.4% | 62.9% | 33.2–45.6% |
| 20 m | 58,468 | 39.6% | 65.9% | 33.2–46.0% |
| 40 m | 58,429 | 41.6% | 64.6% | 33.7–48.5% |
| 80 m | 58,490 | 58.9% | 46.3% | 49.0–64.1% |

For sensitivity, remove all weather views of one aircraft and flight phase together. The ranges describe this particular design. They are not confidence intervals. Three other approaches retain the full fresh signed difference by construction because the injected step does not change their chosen time shift. The time-varying hidden age still biases their absolute estimates. The asymmetry reverses when hidden age clears at the event instead of appearing. With the initial fit the positive and negative hit rates become 95.6% and 47.9%.

The results argue against fitting the camera clock using suspected discrepancy samples. Keep independent timing evidence and allow unresolved outcomes during timing outages. These data cannot attribute a discrepancy to spoofing, jamming or any particular real-world cause.

## Reproduce

The original bounded worker stopped at its own UTC deadline. Keep the ordered local blocks, calibration inputs and study definition. Their axes index view, case, size, arm, method and field. The deterministic seed is 18,000,000 plus 1,000 times the zero-based block index plus 10 times the flattened case and size index. It is combined with each view key inside the simulator. Repeated signs share each draw. Control cells with different assigned magnitudes have different seeds.

```powershell
python -B -m airwatch.clock_conclusion Results/clock Results/final --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_clock_conclusion airwatch.test_flight_alignment
```

The first command requires the completed local study and a fresh output path. It checks the worker deadline, block indices, dimensions, binary outcomes, missing results, signed errors, decision flags, timing bounds and frozen prefix. It records local hashes of the ordered block contents, code and reports. The second command includes checks on the public summaries without any private recording.
