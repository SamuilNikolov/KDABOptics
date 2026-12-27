# First 180 exploratory draws at 1 Hz

**The screen removed most false responses under moderate shared delay, but lost genuine shifts and failed under older states.** This is an early synthetic comparison at first response. It is not a field false-alarm rate. Selection and training used different draws. The final reserved test is still pending.

[Protocol and definitions](COHERENCE.md) · [Ticket board](TICKETS.md)

## How much is lost when screening?

Batches 180 through 359 contain 10 complete timing blocks on the same ten simulated DA62 and A320neo views. Each row has 1,800 controls and 1,800 trials for each sign. A successful shift must have the correct sign and verified visual link, occur after onset and have a silent matched control. All misses count. The last column requires an additional error of 5 m or less, over all 3,600 shifted trials.

| Scenario | Screening rule | False controls | Forward successes | Backward successes | Within 5 m |
|---|---|---:|---:|---:|---:|
| Both timing paths delayed | Original | 414 | 258 | 503 | 214 |
| | Fixed 0.65 s allowance | 66 | 192 | 552 | 157 |
| | Calibrated seconds | 7 | 157 | 444 | 136 |
| | Report features | 10 | 184 | 412 | 145 |
| | Report and optical features | 13 | 198 | 439 | 159 |
| Only API delay changes | Original | 3 | 587 | 566 | 828 |
| | Fixed 0.65 s allowance | 0 | 379 | 368 | 544 |
| | Calibrated seconds | 0 | 301 | 301 | 461 |
| | Report features | 1 | 382 | 257 | 485 |
| | Report and optical features | 1 | 403 | 281 | 521 |
| Hidden state age rises by 0.75–1.30 s | Original | 1,192 | 4 | 19 | 4 |
| | Fixed 0.65 s allowance | 1,180 | 2 | 23 | 4 |
| | Calibrated seconds | 1,073 | 9 | 71 | 6 |
| | Report features | 895 | 18 | 145 | 14 |
| | Report and optical features | 949 | 14 | 127 | 15 |

The fusion screen cut the moderate shared-delay false-control fraction from 23.00% to 0.72%. With only an API delay change, success fell from 1,153/3,600 to 684/3,600. That is 469 fewer correctly signed paired responses. Under severe hidden age, fusion still flagged 52.72% of controls. The simpler seconds rule had fewer false responses in the moderate case and substantially more in the severe case. Keep the current runtime defaults while investigating timing provenance.

## Does the extra camera evidence help?

Both alternatives below start from the same camera-supported candidate. Only the second score adds camera residuals and motion information. Values are fusion minus report features, percentage points ± one paired standard error across ten timing blocks. Positive values are undesirable for controls and desirable for shifted responses. All results condition on the same fixed views, training data and thresholds.

| Scenario | False controls | Forward successes | Backward successes |
|---|---:|---:|---:|
| Shared delay | +0.17 ± 0.08 | +0.78 ± 0.29 | +1.50 ± 0.31 |
| Only API delay changes | 0.00 ± 0.00 | +1.17 ± 0.19 | +1.33 ± 0.42 |
| Severe age | +3.00 ± 0.44 | −0.22 ± 0.12 | −1.00 ± 0.28 |

The severe scenario reverses the benefit. A report moving along a straight path can lag behind the camera by the same distance as a physical displacement. More precise visual tracking alone cannot establish which occurred.

## Sensitivity to assumed age

Allowing 1.30 s plus 1.96 times the estimated displacement uncertainty cut severe false controls to 2/1,800. The same rule retained just 151/3,600 paired shifts under API delay alone. The allowance trades sensitivity for specificity and is not a recommended operating point.

Reproduce with the three commands in the [study plan](COHERENCE.md) using `--end 360` and a complete cache. The camera audit matched every corresponding overall release-control, retained, paired and within-5-m count in the main report. The zero and 0.65 s sweep endpoints without the uncertainty term reproduced the original and fixed screens. The exploratory and reserved results must remain separate.
