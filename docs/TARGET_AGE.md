# A receiver clock correction does not establish the age of each position

With a shared 500 ms clock offset, calibration on other simulated turns detected 617 of 768 forward discrepancies. Adding just **100 ms of hidden age on the target alone** reduced that to 323. The detector produced nine false warnings at zero shift. A second, noisy reading of the additional age recovered many of those detections.

[All comparisons](metrics/target_age.csv) · [Packet simulation](../airwatch/target_age.py) · [Study](../airwatch/target_age_study.py) · [Previous common calibration](LAG_POOL.md)

## Independent age measurements

The table uses analytical KDAB turn geometry and +25 m discrepancies that rotate with the aircraft. The correction from the other aircraft is frozen. Each cell shows **correct-side forward warnings / false warnings on the zero-shift control**. All methods start with 960 scheduled combinations. 768 have usable optical comparisons, and 702 remain when an independent packet reading is required.

| Extra target age | Common only, 768 | Use reading when present, 768 | Require reading, 702 | Known extra age, 768 |
|---|---:|---:|---:|---:|
| None | 617 / 0 | 638 / 0 | 587 / 1 | 617 / 0 |
| 100 ms | 323 / 9 | 538 / 2 | 587 / 1 | 618 / 0 |
| 250 ms | 40 / 155 | 384 / 41 | 585 / 1 | 617 / 0 |
| 500 ms | 0 / 605 | 246 / 136 | 586 / 1 | 619 / 0 |
| 500 ms first report only | 271 / 31 | 509 / 18 | 586 / 1 | 618 / 0 |
| Ramp to 500 ms | 15 / 247 | 324 / 58 | 587 / 1 | 619 / 0 |
| Intermittent 500 ms | 231 / 193 | 442 / 55 | 587 / 1 | 619 / 0 |

At 500 ms additional age, calibration alone also reversed 104 forward shifts. Using the reading when present reversed 19. Requiring it reversed none but lost all support for 66 combinations. On the 702 jointly supported sequences at 100 ms, requiring the reading recovered 587 versus 306 correct-side warnings. At zero extra age this same comparison was 587 versus 572.

In the straight controls at 500 ms, requiring the extra reading yielded 598 correct forward warnings and two false warnings in 702 sequences. Common calibration alone produced zero correct and 597 false warnings in 768. This comparison assumes earlier calibration turns from other aircraft. A straight flight cannot independently identify its constant timing offset.

## What is being assumed

The second reading is simulated. It directly estimates the **difference** between target age and the common calibration, with independent uniform ±50 ms error and 40% omission probability. No real receiver has been shown to supply it. If both clocks inherit the same delay the result can fail, as demonstrated by the [shared age tests](AGE_FAULTS.md). The known-extra column supplies only that extra age. The estimated common time, packet jitter, position noise and optical error remain.

Reuse the [held-out target reports](LAG_POOL.md#method-and-reproduction) and sample position again at the changed time. This differs from adding a timing error to the transferred correction while keeping reported positions fixed. Test the final four 1 Hz opportunities. The ramp adds 125 ms at each step. Bursts begin with probability 0.30 and persist with probability 0.75. Each schedule reuses the same jitter, losses, errors and age readings across alternatives. A position with no usable time correction can be omitted. A single surviving packet can support the mean. The threshold is 20 m on the mean horizontal vector. There is no multiple-packet confirmation in this experiment.

The 960 scheduled combinations repeat ten segments, six optical draws and 16 shared schedules for each segment. Omitted packets and repeated skies or noise samples cannot be counted as additional independent flights. The stable result under different age patterns is conditional on the same simulated reading errors across them.

## Repeat

```powershell
python -B -m airwatch.target_age_study Results/lag-pool.sqlite Results/lag-motion.sqlite Results/turn.sqlite Results/target-age.sqlite Results/target_age.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_target_age
```

The local v1 archive holds 80 schedules, 480 report sequences and 1,920 outcome arrays. Use the [turn decoder](../airwatch/turn_study.py). Extra and observed seconds are float64 (16,4). Report and change arrays are float64 (16,4,2) east and north metres. Outcomes store float64 residual metres (96,4,2) and uint8 status (96,4) with optical draw first and report draw second. The parent masks preserve specific reasons for absent observations. The first 60 no-change common controls must reproduce the earlier vectors. In the CSV, event means a warning at zero shift or a correctly signed warning on shifted trials. Reverse counts opposite directions. Paired counts restrict to common support with common calibration. New and lost counts include changes in support. Packet status totals include all 3,840 held-out opportunities per row.
