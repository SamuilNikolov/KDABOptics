# When hidden age cancels an along-track shift

**All ten screens missed all 1,200 simultaneous forward shifts in the matched 0.9 s delay test.** The original detector had usable optical data in 1,199 histories. The result measures a deliberate ambiguity at 1 Hz. It does not estimate the frequency of such events in airport traffic.

[Detector results](metrics/pulse/age_cancel.csv) · [Geometry](metrics/pulse/age_cancel_geometry.csv) · [First-alert models](FIRST_CALIBRATION.md)

[Can changes in reported velocity help?](CANCEL_VELOCITY.md)

[How much does an independent sample timer help?](RELATIVE_CLOCK.md)

## Why compare to a second control?

At constant velocity v, a report sampled an extra time d ago and shifted forward by v × d gives exactly the same position and velocity as a timely report. The camera sees the same aircraft in both worlds. Comparing only to a delayed control makes the two reports look very different. A timely control reveals the ambiguity.

The synthetic challenge fixes the displacement magnitude to the straight-line distance between the true positions at the delay change and 0.9 seconds earlier. It stays constant while the direction follows the flight path. The 1,200 matched trajectories span 25.42–62.87 m, averaging 43.05 m. They include speed changes. We retain the same optical inputs, bias changes, outage, losses and observation noise for each comparison.

| Extra age | Direction | Median first position gap to a normal unshifted report | Median velocity gap |
|---|---|---:|---:|
| 0 | Forward | 34.20 m | 0 m/s |
| 0.9 s | Forward | **0.38 m** | 0.99 m/s |
| 0.9 s | Backward | 68.40 m | 0.99 m/s |
| 1.8 s | Forward | 34.23 m | 1.97 m/s |

Of the 1,199 first released reports after coincident onset, 92.66% (SE 0.93 percentage points) were within 3 m in the 0.9 s forward case. Only 27.11% were also within 0.5 m/s. Across all 6,777 post-change releases the median position gap rose to 3.66 m and 41.74% stayed within 3 m. These are illustrative tolerances measured on simulator pairs before association. A receiver cannot observe the counterfactual.

## First declarations

Each cell uses 1,200 histories per sign. The control count is for the same delay and zero displacement. Supported requires a verified first declaration of the correct sign, a lower bound above 10 m that does not exceed the actual shift, and silence on that matched control. The point estimate can still be inaccurate. The first-only interval filters require agreement with the original trigger and get no retries.

| Screen | Extra age | Control declarations | Forward supported | Backward supported | Backward supported and within 5 m |
|---|---:|---:|---:|---:|---:|
| Original pair | 0 s | 0 | 4 | 1 | 0 |
| Original pair | 0.9 s | 1 | 0 | 366 | 0 |
| Frozen interval | 0.9 s | 1 | 0 | 298 | 1 |
| First, optical groups | 0.9 s | 0 | 0 | 71 | 15 |
| First, worst profile | 0.9 s | 0 | 0 | 10 | 3 |
| Original pair | 1.8 s | 375 | 0 | 367 | 0 |
| Extended ray guard | 1.8 s | 6 | 0 | 576 | 0 |

The original pair already has low sensitivity to shifts of this size at zero extra age. Its backward improvement at 0.9 s comes with large point errors. The optical grouping sacrifices 24.58 percentage points of backward support (paired SE 0.92) to get 15 estimates within 5 m. Under 1.8 s of hidden delay the original control rate reaches 31.25%. A quiet screen cannot rule out displacement, and an alert cannot establish the cause.

The table uses simultaneous changes. The CSV includes offsets of −3, 0 and +3 seconds relative to the age change and the [small-shift panel](FIRST_CALIBRATION.md). The offset rows repeat controls. Reference differences compare to zero extra age at the same offset or the small panel's late step. Pair differences use the original detector within the same condition. Uncertainty uses ten blocks of twelve seeds, preserving all clips and matched conditions.

## Replay

Use the same cache and SmallHidden archive as the [first-alert test](FIRST_CALIBRATION.md).

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.age_cancel_trials "$r/Cadence836" "$d/AgeCancel" --until $until
python -m airwatch.age_cancel_geometry "$r/Cadence836" "$d/AgeCancel" "$d/age_cancel_geometry.csv" --until $until
python -m airwatch.age_cancel_results "$d" "$d/age_cancel.csv"
python -m unittest airwatch.test_age_cancel
```

The 120 new seeds (856008–856127), ten reused held synthetic clips, nine conditions and three arms generated 32,400 histories of up to 16 simulated seconds. Completed archive blocks spanned 03:46:35–03:51:13 UTC on 27 December 2026 (4 min 38 s excluding the first block and scoring), overlapping the small-shift study.
