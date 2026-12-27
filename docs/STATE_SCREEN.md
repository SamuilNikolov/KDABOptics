# How many alerts survive an allowance for hidden age?

In the [mixed displacement and ageing study](JOINT_FAULTS.md), a **750 ms allowance plus twice the estimated uncertainty** reduced first responses in zero-shift controls from 3,497 to 34 of 33,600. The cost was steep. Of 67,200 shifts, strict hits fell from 9,070 to 4,341. Almost all retained hits came from 40 and 60 m shifts.

[Full results by size, condition and horizon](metrics/pulse/screen.csv)

## First decision

| Screen | Control responses | Wrong direction | Signed and quiet | Also within 5 m |
|---|---:|---:|---:|---:|
| All camera-supported responses | 3,497 | 379 | 18,718 | 9,070 |
| 600 ms plus 2σ | 355 | 5 | 12,803 | 5,551 |
| 750 ms plus 2σ | 34 | 0 | 9,683 | 4,341 |
| Calibrated metres, 1% | 17 | 0 | 3,736 | 954 |
| Calibrated seconds, 1% | 22 | 0 | 9,022 | 4,019 |
| Calibrated raw margin, 1% | 46 | 0 | 9,977 | 4,500 |
| Calibrated Huber margin, 1% | 35 | 0 | 9,900 | 4,489 |

The Huber screen retained 148 more strict hits than the 750 ms rule, a paired gain of 0.22 percentage points (SE 0.06). At +3.5 s, those two screens retained 4,458 and 4,325 hits with 29 and 25 control responses. No threshold eliminates the ambiguity. Using the Huber screen at the first decision gave **0, 33, 1,661 and 2,795** strict hits out of 16,800 trials per size, ordered from 15 to 60 m. Do not interpret a suppressed response as a clean feed.

## Method and limits

The fixed rule accepts a raw displacement when its absolute magnitude exceeds speed times the age allowance plus twice the estimated standard error of the shift. At 40 m/s and 4 m uncertainty, the 750 ms rule requires more than 38 m. The simulated age change was bounded at 750 ms. This is a sensitivity assumption that would need independent justification in a field deployment.

The calibrated alternatives use absolute distance, distance divided by speed, or excess absolute distance above 750 ms of travel divided by uncertainty. The Huber version uses the [learned estimate](JOINT_FAULTS.md) in that last statistic and requires agreement with the raw sign. All screens retain the original distance for scoring. The two horizons are separate decisions. No later observations enter the first decision.

For each of 504 development clip and seed combinations, take the largest score among its 14 unshifted variants, assigning silent responses negative infinity. Sort these maxima and select rank ceil(505 × (1 − α)), counting from one. Require a strictly higher score to pass. The 1% and 5% labels are development targets. Test clips, disturbances and variant counts differ. There is no guarantee on a new population. The test draws here have already been used in the mixed study, so these comparisons are exploratory.

Control responses include genuinely stale data. Wrong direction counts verified post-onset responses that fail the sign check, regardless of controls. Signed and quiet requires the correct initial and current direction and a silent matched control. The 5 m column adds the distance test. All percentage differences in the CSV compare with the fixed 750 ms rule, paired by ten complete timing blocks. These rates are per simulated trial and cannot be converted to hourly field rates.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.state_screen "$r/JointFit" "$r/screen.csv"
python -m unittest airwatch.test_state_screen
```

Use the local evidence archives from the [reproduction steps](JOINT_FAULTS.md#reproduce-with-the-local-optical-recordings). This analysis leaves the live defaults unchanged.
