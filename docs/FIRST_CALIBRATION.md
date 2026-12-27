# Training specifically for the first alert

**Mean absolute error on the 10–65 m challenge fell from 36.72 to 21.90 m.** The paired reduction was 14.82 m (SE 0.58 m). Only 16.90% of first estimates were within 5 m, up from 9.00%. The new model uses the same 72 observations as the [earlier estimator](BLIND_FIRST.md), with different training data and selection. It does not change the alert threshold or the tower defaults.

[All 240 comparisons](metrics/pulse/first_calibration.csv) · [Fitted parameters](metrics/pulse/first_calibration.json)

[What happens when latency cancels the shift?](AGE_CANCEL.md)

## What the error describes

Every estimate is evaluated on the **first** original two-fix bound exceeding 10 m in absolute value. These are 3,154 of the 32,400 histories on the new panel, including controls, incorrect triggers and links that cannot be verified. The rest have no first estimate. The target is signed displacement at that release. A correct directional claim requires the whole interval to clear ±10 m on the correct side, a true shift over 10 m and a verified association. An interval on an unverified link must include both zero and the displacement to count as covered.

| Panel | Method | Coverage | Mean full width | Correct claims | Wrong claims | Mean absolute error |
|---|---|---:|---:|---:|---:|---:|
| Small shifts | Frozen | 67.95% | 89.67 m | 2,360 | 370 | 36.72 m |
| Small shifts | First | 89.32% | 90.35 m | 1,633 | 52 | 21.90 m |
| Small shifts | First, worst profile | 97.18% | 124.01 m | 1,106 | 17 | 21.90 m |
| Small shifts | Original model, worst profile | 94.01% | 144.30 m | 1,085 | 37 | 36.72 m |
| Broader delays (6,766 alerts) | Frozen | 86.54% | 90.74 m | 5,856 | 356 | 21.69 m |
| Broader delays | First, worst profile | 94.68% | 109.95 m | 4,243 | 29 | 20.57 m |
| Changing shifts (6,960 alerts) | Frozen | 93.75% | 91.71 m | 6,372 | 47 | 18.18 m |
| Changing shifts | First, worst profile | 95.93% | 114.25 m | 4,197 | 5 | 18.70 m |

The pooled first estimator missed its 90% coverage target on the broader delay (85.43%) and changing shift (88.45%) panels. The conservative variant gives up many correct claims. Retraining slightly worsened point accuracy for changing shifts. No method guarantees coverage in new conditions.

## Design

The added panel pairs a uniform 10–65 m permanent displacement in each direction with a zero-shift control. Displacement onset varies by ±3 s around the hidden timing change. Extra age ranges from 0.10 to 1.80 s. The nine conditions cover stable timing, a step, recovery, a ramp, repeated episodes, doubled velocity drift, uncorrected camera yaw, both impairments and a separate velocity clock. They share the same loss, receiver outage and noise draws within a group. No true sample timestamp is supplied. The camera uses simulated reference corrections except in the two yaw stress cases.

The new model fits a 32-unit, three-quantile network for 24 epochs on 3,009 verified first crossings from the first half of the development seeds of all three panels. The older neural baseline used eligible prefixes on a different training set. This comparison measures the combined change. The second half of each panel calibrates interval padding using the finite-sample 90% rank. The worst-profile rule takes one fixed maximum over the pooled cutoff and development profiles with at least 30 examples. No profile label is used at inference. Alternatives split by trigger sign and either speed (45 m/s) or whether the optical uncertainty range over 0–1.8 s extra age includes zero. Paired standard errors use ten groups of twelve held seeds. Reused clips limit generalization.

## Replay

Use the local optical cache, [range](BLIND_BAND.md) and [change](BLIND_DIRECTION.md) archives. Choose fresh output paths. Omit the training and model arguments to use the published parameters.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.small_hidden_trials "$r/Cadence836" "$d/SmallHidden" --until $until
python -m airwatch.first_calibration_results "$d" "$d/first_calibration.csv" --train --model "$d/first_calibration.json"
python -m unittest airwatch.test_first_calibration
```

The new 36 development seeds on 14 clips and 120 held seeds on ten separate clips generated 13,608 and 32,400 histories of up to 16 simulated seconds each. Completed blocks spanned 03:43:42–03:50:13 UTC on 27 December 2026 (6 min 31 s excluding the first block, fitting and scoring).
