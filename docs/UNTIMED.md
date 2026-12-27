# How far can one camera get without a position clock?

The [signed interval study](BLIND_BAND.md) evaluates a neural correction at the same decisions and tests broader hidden age changes.

**The smallest shifts still evade measurement.** Across nine timing patterns, the learned two-fix rule supported only 14 of 2,844 shifts below 25 m. None of those 14 first estimates came within 5 m of the true displacement. The same rule supported 4,985 of 10,800 shifts of 65–120 m. This is a synthetic single-target result under hidden age changes and simulated optical calibration.

**More supported decisions did not ensure better distance estimates.** The learned pair rule raised support from 4,114 to 5,953 of 21,600 shifts versus the calibrated motion step, a paired gain of 8.51 percentage points (SE 0.38). Yet on the 3,836 shifts both supported, its mean absolute error increased by 10.19 m (SE 0.39). A separate learned correction to the pair estimate supported 5,317, with a 3.53 m error reduction (SE 0.88) on the 3,708 histories it shared with the step rule.

[All timing conditions](metrics/pulse/untimed.csv) · [Size and paired error comparisons](metrics/pulse/untimed_sizes.csv) · [Frozen models](metrics/pulse/untimed.json)

## Same calibration challenge for every rule

The reporting cutoff is strictly above 10 m. The development target is 2% for any excess across the group. Each group consists of nine matched triplets, each with one unshifted control and two signed shifts. Affected groups count any excessive claim, including on shifted histories. The error column averages absolute errors at the first qualifying claim only on supported histories.

| Rule | Supported / 21,600 | Within 5 m | Mean error | Controls flagged / 10,800 | Affected groups / 1,200 |
|---|---:|---:|---:|---:|---:|
| Motion step with camera check | 4,114 | 982 | 19.16 m | 0 | 3 |
| Current ray | 34 | 0 | 49.02 m | 0 | 0 |
| Two early fixes | 4,919 | 938 | 29.48 m | 29 | 19 |
| Smaller agreeing magnitude | 5,276 | 1,161 | 19.54 m | 10 | 25 |
| Timing bracket | 5,258 | 1,036 | 20.02 m | 2 | 11 |
| Learned step | 5,799 | 1,283 | 21.23 m | 0 | 11 |
| Learned ray | 3,589 | 468 | 24.76 m | 0 | 2 |
| Learned pair | 5,953 | 1,323 | 26.26 m | 2 | 9 |
| Corrected pair | 5,317 | 1,095 | 14.94 m | 0 | 4 |

The corrected pair supported 2,075 forward versus 3,242 backward shifts out of 10,800 per direction. It supported 737 of 7,956 shifts in the middle band of 25–65 m and measured only 113 within 5 m. Averaging over the full size distribution obscures that weakness. This study deliberately includes more large shifts than the [measurement aid comparison](MEASUREMENT_AIDS.md). The rates from those two panels should not be compared directly.

## Inputs and controls

No method receives an attached position timestamp, an age label or the true change time. The simulator shares the [1 Hz receiver and velocity model](MEASUREMENT_AIDS.md), including independent drift, jitter and a 2.5 s outage on one receiver. Additional age is 550–1,200 ms when fully active. It affects both position and velocity except in the separate-channel case.

* Ordinary has no additional age. Late adds it at the transition. Recover removes it. Old retains it throughout.
* Ramp introduces it over four seconds. Brief applies it for 2.5 s. Repeat alternates 1.5 s on and off.
* Separate leaves velocity on the ordinary clock. Yaw omits the surveyed-bearing correction. The latter two use the late position pattern. The other camera conditions use simulated static references.

All imposed spatial shifts persist. Magnitudes span 10–120 m uniformly and onset can lead or trail the timing transition by up to three seconds. A shift still requires camera support. Zero claims cannot establish that the position is valid.

## Estimators

The motion step uses the [verified optical change check](MEASUREMENT_AIDS.md). The ray estimates displacement along the aircraft's travel direction from the current optical observation. After nominal 250 ms centering, add another 600 ms of travel, halfway across the additional age range. The pair estimate uses motion relative to the two earliest eligible positions in the [current optical link](AID_CYCLE.md), integrated over at most twelve fixes. Require the ray and pair signs to agree.

Overlap takes the smaller agreeing magnitude. Bracket subtracts 1.2 s of travel from the pair magnitude and 600 ms from the ray magnitude before taking the smaller remaining amount. It then applies the calibrated allowance. The position estimates in the table are the original magnitudes before subtracting allowances.

Learned rules use 54 inputs including the step, projected ray, integrated progress, time span, apparent baseline offset and sensitivity to unobserved age. The corrected pair first uses a Huber regression to adjust magnitude without changing sign. The other learned variants retain their original estimates. Fit upper quantile allowances for each. All features use only the current linked prefix.

For the corrected pair, split the 24 fitting seeds in half between the point estimate and its allowance. Other regressions use all 24. Use a separate 24 seeds for group calibration on 14 training clips. Test on 120 new seeds with ten reused synthetic clips. Paired errors use ten blocks of twelve seeds. Common-history comparisons use each method's own first qualifying release, which can differ between methods. Tiny common sets cannot establish uncertainty, even when an empirical standard error rounds to zero. No rule changes the live monitor.

## Replay

Use the local optical cache, fresh output names and the published weights for the size analysis.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.untimed_trials "$r/Cadence836" "$d/Untimed" --until $until
python -m airwatch.untimed_results "$d/Untimed" "$d/untimed.csv" --freeze "$d/untimed.json"
python -m airwatch.untimed_sizes "$d/Untimed" "$d/untimed_sizes.csv"
python -m unittest airwatch.test_untimed
```

The first and last saved blocks were 02:57:01 and 03:04:12 UTC on 27 December 2026, 7 min 11 s apart excluding the first block and scoring. The 32,400 held histories each cover up to 16 simulated seconds.
