# Severe hidden age and recovery

A cutoff that handles old positions can fail when positions become fresh again. In a simulated 1 Hz stream, direction-specific calibration including severe age onset produced **9 false controls out of 1,800** during onset but **681 out of 1,800** during severe recovery. Including both directions in calibration reduced those counts to nine and five. On shared-delay shifts, correct responses then fell from 505 to 155 out of 3,600.

[Results by direction and size](metrics/pulse/motion_stress.csv) · [Matched recovery replay](../airwatch/motion_reverse.py) · [Threshold comparison](../airwatch/motion_stress.py)

## Design

Reuse the [relaxed repeated gate](MOTION_SCREEN.md), ten views and exploratory timing batches 180–431. Calibrate on the first 72 batches, evaluate on the remaining 180. Use the same signed shifts and a silent matched control requirement. For the new severe recovery arm, apply the original 0.75–1.30 s hidden age offset **before** the change instead of after it. The perturbation uses local velocity. Keep the change time, loss, camera observations and delivered reports otherwise identical. All 7,560 paired severe-onset histories reproduced the original candidate archive before scoring recovery.

The score is absolute estimated displacement divided by speed. One alternative subtracts 1.96 times the estimated standard deviation from absolute displacement before dividing. That multiplier is a sensitivity test with no claim of statistical coverage. Every cutoff uses episode maxima on unshifted calibration controls. At evaluation, release at the first score strictly above the cutoff. No future maximum enters that decision.

- **Ordinary** includes API-only, shared delay and moderate age onset.
- **Onset** adds severe age onset.
- **Both** adds both moderate and severe recovery to Onset.

The symmetric rule uses a single 1% calibration allowance per scenario, at most seven releases in 720 controls. The directional rule splits the allowance evenly between signs, at most three per sign for the same 720 histories. This rounding makes it slightly stricter. The active condition is never an input to the decision.

## Results

The table uses no uncertainty penalty. The first three count columns are false controls per 1,800. The final columns are shared-delay paired successes out of 1,800 per sign. The small-shift subset covers both signs at 10, 15, 20 and 25 m, out of 2,400.

| Calibration | Cutoff | Shared false | Severe onset false | Severe recovery false | Shared forward | Shared backward | Small shared shifts |
|---|---|---:|---:|---:|---:|---:|---:|
| Ordinary | Symmetric | 10 | 1,151 | 633 | 181 | 543 | 239 |
| Ordinary | Directional | 5 | 1,086 | 681 | 387 | 467 | 278 |
| Onset | Symmetric | 0 | 15 | 6 | 38 | 122 | 0 |
| Onset | Directional | 0 | 9 | 681 | 388 | 117 | 109 |
| Both | Symmetric | 0 | 15 | 6 | 38 | 122 | 0 |
| Both | Directional | 0 | 9 | 5 | 38 | 117 | 0 |

The ordinary directional rule looked attractive on shared delay. It also released 370 moderate-recovery controls versus 12 for the ordinary symmetric rule. It learned a permissive positive cutoff near 0.32 s because calibration lacked age recovery. Including severe onset raised the negative cutoff to about 1.46 s while leaving the positive one low. Calibrating both directions raised the positive cutoff to about 1.44 s. These choices describe the simulated timing assumptions, without identifying the cause of any particular discrepancy.

For the symmetric rule, adding both fault directions reduced severe-onset and recovery false responses by 63.11 ± 0.78 and 34.83 ± 0.69 percentage points respectively. Under shared delay, forward and backward successes fell by 7.94 ± 0.45 and 23.39 ± 0.70 points. These are paired standard errors over ten complete timing blocks. Adding the 1.96 uncertainty penalty under Both changed shared-delay successes from 160 to 162 and left zero small shifts recovered. High confidence in a quiet feed is unwarranted when the method misses all reviewed small displacements.

## Reproduce

Use the local exploratory candidate archive from the [motion gate study](MOTION_SCREEN.md#reproduce). The 45 overlapping ordinary symmetric rows matched its cutoffs, releases, paired successes, five-second responses and accuracy counts. The new run uses no reserved confirmation outcomes.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.motion_reverse "$r/screen" "$r/Cadence836" Results/pool.npz Results/reverse.npz --until $until
python -B -m airwatch.motion_stress Results/pool.npz Results/reverse.npz Results/stress.csv
python -B -m unittest airwatch.test_motion_stress airwatch.test_motion_screen
```
