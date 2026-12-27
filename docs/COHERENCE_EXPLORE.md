# What the camera added at 1 Hz

[Where the missing candidates went](COHERENCE_LOSSES.md)

The full exploratory split comprises 900 simulated timing draws on ten reused optical views, or 9,000 histories per arm and scenario. It includes the earlier [pilot](COHERENCE_PILOT.md). This is a stress test of along-track displacement estimates, with no live feed or independent aircraft position measurement. The [study plan](COHERENCE.md) specifies a separate confirmation period.

**The camera features improved some displacement decisions, but also produced more false responses under shared delay.** Of 9,000 shared-delay controls, 2,068 triggered without additional screening. The calibrated report score released 61 and the score with camera features released 90. On the two shifted arms together, adding camera features raised correctly signed paired responses from 3,171 to 3,312 out of 18,000. Only 870 of the latter were within 5 m of the injected displacement.

## First response

For each scenario, there are 9,000 unshifted controls, 9,000 forward shifts and 9,000 backward shifts. A success needs the correct sign, a verified visual link, a response after the shift and no response on the paired control. The accuracy column uses all 18,000 shifted histories, including missed detections. **Every rule already starts with a camera-supported candidate.** The report score uses report characteristics for subsequent screening. Fusion adds optical information to that screening.

| Timing condition | Screen | False controls | Forward | Backward | Within 5 m |
|---|---|---:|---:|---:|---:|
| Shared delay | Original | 2,068 | 1,351 | 2,533 | 1,133 |
| | 0.65 s allowance | 324 | 1,048 | 2,770 | 867 |
| | Calibrated seconds | 31 | 852 | 2,280 | 744 |
| | Report | 61 | 1,008 | 2,163 | 795 |
| | Fusion | 90 | 1,047 | 2,265 | 870 |
| API delay change only | Original | 7 | 3,024 | 2,912 | 4,316 |
| | Report | 1 | 1,963 | 1,317 | 2,447 |
| | Fusion | 1 | 2,062 | 1,438 | 2,628 |
| Hidden age rises 0.75–1.30 s | Original | 5,974 | 40 | 119 | 34 |
| | Report | 4,536 | 121 | 725 | 103 |
| | Fusion | 4,775 | 99 | 656 | 93 |

For shared delay, 7,050 forward and 5,149 backward shifts had **no initial candidate**. Fusion abstained on 886 and 1,538 more. Of the 1,064 and 2,313 releases, 1,047 and 2,265 met the paired success definition. Improving a score that operates on existing candidates cannot recover an absent track.

The 3.5 s revision changed shared-delay fusion false controls from 90 to 72, but also reduced paired successes from 3,312 to 3,179 and accurate estimates from 870 to 735. A revised decision cannot recall an earlier alert. Under severe age the revision still falsely released 4,672 of 9,000 controls. The calibration target of 1% did not hold under that fault.

## How large a shift can we see?

Shared delay, first fusion response, 1,500 trials per sign and size. The within-5-m counts use both signs together out of 3,000. These results condition on the simulated shifts, timing distribution, link gate and ten particular views.

| Shift | Forward | Backward | Within 5 m |
|---|---:|---:|---:|
| 10 m | 0 | 84 | 0 |
| 15 m | 2 | 148 | 3 |
| 20 m | 23 | 230 | 41 |
| 25 m | 83 | 385 | 124 |
| 40 m | 350 | 623 | 298 |
| 60 m | 589 | 795 | 404 |

A 10 m response in the right direction can still miss the true displacement by more than 5 m. Even at 60 m, fewer than half of all shifted histories succeeded under this rule. A delay that moves the apparent position backward can obscure a forward shift and exaggerate a backward shift. Do not interpret the asymmetry as evidence of intent.

## Paired incremental camera comparison

Fusion minus report screening in percentage points, with one paired standard error over 50 complete timing blocks. A positive change means more false alerts in column two and more correctly signed paired responses in columns three and four. These errors do not account for differences between real sites or aircraft.

| Condition | False controls | Forward | Backward |
|---|---:|---:|---:|
| API only | 0.00 ± 0.00 | +1.10 ± 0.14 | +1.34 ± 0.14 |
| Shared delay | +0.32 ± 0.08 | +0.43 ± 0.11 | +1.13 ± 0.19 |
| Hidden age increase | +0.67 ± 0.09 | +0.13 ± 0.11 | +1.23 ± 0.18 |
| Age clears | −0.16 ± 0.11 | −0.09 ± 0.14 | +0.97 ± 0.13 |
| Severe age increase | +2.66 ± 0.23 | −0.24 ± 0.06 | −0.77 ± 0.19 |
| Age clears with velocity error | −0.24 ± 0.11 | −0.38 ± 0.15 | +0.88 ± 0.11 |

## Age sensitivity

At the first response under shared delay, a 0.65 s speed-scaled allowance plus 1.96 times the estimated uncertainty lowered false controls to 3/9,000 with 2,737/18,000 paired successes. Under severe age, the same rule released 4,946 false controls. Raising the allowance to 1.30 s with that uncertainty term reduced severe-age false controls to 17 but retained only 819 paired successes. In the ordinary API-delay case that conservative rule recovered just 617/18,000. An allowance wide enough to cover a large timing error can hide real displacement. These are sensitivity checks. No threshold or production default was changed.

## Reproduction and consistency

[Primary scores](metrics/pulse/coherence_explore.csv) · [Camera strata](metrics/pulse/coherence_camera_explore.csv) · [Allowance grid](metrics/pulse/coherence_age.csv)

Use the [replay instructions](COHERENCE.md) with exclusive end 1080. Batches 180 through 1079 enter these results. The aggregate checker requires no local media. It verifies 1,120 score rows and 4,800 paired comparison rows, including denominators, disjoint outcomes, nested successes, discordant counts and agreement across size and angle partitions. The zero and 0.65 s no-uncertainty rows of the 1,792-row grid also matched the original and fixed allowance screens in all 16 scenarios.

```powershell
$d = 'docs/metrics/pulse'
python -B -m airwatch.coherence_check "$d/coherence_explore.csv" "$d/coherence_camera_explore.csv"
python -B -m unittest airwatch.test_coherence_check
```

The licensed [real-video checks](FOOTAGE.md) test image localization separately. Those recordings have no synchronized position truth. None of these results establish real spoofing or jamming detection performance.
