# One false-alarm budget for two decisions

**The extra report helped in the planned comparison, but the improvement was small.** At 1 Hz with 5% of available position timestamps replaced by later pulse times, the joint check supported 186 backward displacements within 5 m in 10,800 histories. The immediate check supported 155. The difference was **+0.287 ± 0.049 percentage points**. Across eight clock challenges the joint check flagged more unshifted histories, 20 versus 14. Both exceeded the 0.1% calibration target on these held-out timings.

[Plan recorded before evaluation](IMAGE_JOINT_PLAN.md) · [Counts](metrics/pulse/image_joint.csv) · [Paired changes](metrics/pulse/image_joint_pairs.csv) · [Control unions](metrics/pulse/image_joint_controls.csv) · [Thresholds](metrics/pulse/image_joint.json)

## What changed

The [previous comparison](IMAGE_CONFIRM.md) allowed two separately calibrated decisions, which doubled the original calibration count from 8 to 16. Here one limit applies to the entire history, including both decisions and all eight calibration conditions. We kept both networks frozen. Each new threshold allows 8 of 8,064 calibration controls through. The cutoff is fitted on control histories only.

A candidate may be accepted immediately. If declined, the next timestamped report may confirm the same displacement within 3.5 seconds. It cannot change an accepted decision or revise the original distance. The same camera track must corroborate the required observations. Only the later decision uses the new report.

### Predeclared comparison

All rows use the same 10,800 histories per direction and 10,800 paired controls. Counts within 5 m require verified association, the right direction, both shift and estimate over 10 m in that direction, and no call on the paired control. Misses remain in the denominator.

| Strict, expanded calibration | False controls on 5% substitutions | Supported forward / backward | Within 5 m forward / backward | Any false call across eight challenges |
|---|---:|---:|---:|---:|
| Immediate | 0 | 1,211 / 240 | 678 / 155 | 14 |
| Joint | 0 | 1,251 / 288 | 694 / 186 | 20 |
| Previous separate thresholds, exploratory | 1 | 1,541 / 510 | 820 / 327 | 84 |

Of the precise backward results, 38 were gained and 7 lost. The forward change within 5 m was +0.148 ± 0.044 points. Overall support rose by 0.370 ± 0.085 points forward and 0.444 ± 0.047 backward. The joint check delayed 61 of its 288 supported backward calls. Those 61 waited about 1.80 seconds on average. This is a trade-off between delay and coverage. No improvement in the distance of a shared call was possible.

The control union counts a history once even when several challenges caused false calls. The joint change was +0.056 ± 0.020 points. The six additional histories show why matching calibration counts does not guarantee matched error on new data. Error bars are one paired standard error across ten groups of 12 timing seeds. Repeated views and correlated challenges limit interpretation.

### Where it fails

| Injected magnitude | Histories per direction | Joint within 5 m forward / backward |
|---|---:|---:|
| 10–25 m | 2,700 | 0 / 0 |
| 25–45 m | 2,700 | 26 / 7 |
| 45–65 m | 2,700 | 202 / 47 |
| 65–120 m | 2,700 | 466 / 132 |

These exploratory slices use the same 5% substitution scenario. Of 186 precise backward results, 175 came from 6,480 DA62 histories and 11 from 4,320 A320neo histories. The ten synthetic views differ in speed and geometry. Aircraft type alone cannot explain that gap. A disagreement under uncertain timing cannot identify the cause of a navigation error.

The result depends on calibration. With the original six conditions the strict joint rule **lost** 17 precise backward calls relative to immediate (248 versus 265). With the expanded set and a wider 0.5% budget the joint change was +6 backward and −15 forward. Restricting the delayed stage to negative estimates preserved the primary backward count but lost 26 precise forward calls versus the joint rule. A two-logit penalty removed the primary gain entirely. These methods remain experimental.

## Local replay

```powershell
python -m airwatch.image_joint_stream --demo -100 --method immediate
python -m airwatch.image_joint_stream --demo -100
```

Both abstain on this example. The original event is at 7.6 s and the joint decision at 8.6 s. Omit the demo to read [local events](IMAGE_SPARSE.md). The earlier report time is distinct from the decision time.

### Reproduce with the local input archives

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_joint "$d" "$d/image_joint.json"
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel joint895000x120 --until $until
python -m airwatch.image_joint_results "$d" "$d/image_joint.csv" "$d/image_joint_pairs.csv" "$d/image_joint_controls.csv" --model "$d/image_joint.json"
python -m airwatch.image_joint_stream --check "$d" --count 8
python -m airwatch.image_joint_stream --check "$d" --source switch --method negative --budget wide --count 2
python -m airwatch.image_joint_stream --check "$d" --source extreme --method penalty --count 2
python -m unittest airwatch.test_image_joint airwatch.test_image_confirm
```

The replay defaults to the published thresholds. Pass `--model "$d/image_joint.json"` to test newly calibrated thresholds. Calibration ran 07:56:35–07:56:42 UTC on 27 December 2026. Seeds 895000–895119 ran 07:57:07–07:58:10, evaluation 07:58:16–07:58:27 and sequential checks 07:58:54–07:59:31. Each synthetic history lasted up to 16 simulated seconds. All issued statuses and accepted decision times agreed across 3,240 sequential histories, including eight delayed acceptances. The 40,542 reports had p95 processing times of 0.79–0.85 ms per run, excluding image processing, rendering and I/O.
