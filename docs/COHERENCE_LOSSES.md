# Where the first-response comparison lost shifts

[Follow-up on weaker motion gates and repeated checks](MOTION_SCREEN.md)

**Most missing shared-delay detections never reached the final screen.** An absent response does not mean the aircraft was invisible. A position history can fail the step checks before a camera path is tested.

## Full exploratory split

The [accounting code](../airwatch/coherence_losses.py) reads only the [exploratory aggregates](COHERENCE_EXPLORE.md). The six columns after the direction are mutually exclusive outcomes for 9,000 synthetic histories per row using the first fusion response. Failed checks include early, wrong-sign or unverified releases. The matched-control column counts otherwise valid releases lost because the corresponding unshifted case also fired. The final two columns are paired successes separated by estimate error.

| Scenario | Shift | No candidate | Screened out | Failed checks | Control also fired | Error over 5 m | Error ≤5 m |
|---|---|---:|---:|---:|---:|---:|---:|
| API only | Forward | 5,971 | 966 | 0 | 1 | 530 | 1,532 |
| API only | Backward | 6,087 | 1,475 | 0 | 0 | 342 | 1,096 |
| Shared | Forward | 7,050 | 886 | 13 | 4 | 604 | 443 |
| Shared | Backward | 5,149 | 1,538 | 6 | 42 | 1,838 | 427 |
| Severe age | Forward | 5,340 | 1,160 | 2,191 | 210 | 53 | 46 |
| Severe age | Backward | 4,858 | 367 | 619 | 2,500 | 609 | 47 |

At 10 m under shared delay, 1,327/1,500 forward and 995/1,500 backward cases never produced a candidate. At 60 m those counts were still 748 and 675. For the two landing views with below 10% transverse motion, only 25/1,800 forward and 20/1,800 backward estimates were within 5 m. For the six views at or above 15%, the counts were 386/5,400 and 378/5,400. Aircraft and speed also changed across the groups. The geometry difference alone cannot explain these counts.

## Which check failed first?

[Instrumented replay](../airwatch/coherence_stage.py) of batches 180–359 only, covering 180 timing draws, ten views, four conditions and three arms. Record the furthest stage reached at any update on each history. Compare all 21,600 original outcomes at both horizons with the saved arrays. Every replay matched exactly. There is no adjustment to the shared tracker.

| Condition | Arm | No fit | No abrupt step | Contrast failed | Below 4.4 | No path | Path or level failed | Candidate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Shared | Control | 7 | 589 | 355 | 277 | 75 | 83 | 414 |
| Shared | Forward | 7 | 828 | 217 | 192 | 131 | 43 | 382 |
| Shared | Backward | 7 | 413 | 346 | 29 | 212 | 27 | 766 |
| API only | Forward | 7 | 562 | 260 | 149 | 202 | 30 | 590 |
| API only | Backward | 7 | 568 | 263 | 157 | 199 | 40 | 566 |
| Severe age | Control | 7 | 248 | 24 | 2 | 311 | 16 | 1,192 |

Each row totals 1,800. Every history delivered at least one report. No abrupt step means the fit never passed the weakest tested motion check, which includes a magnitude floor above 11 m, a standardized threshold of 2.8 and additional scatter and ramp checks. Contrast failed means the candidate did not improve the fit enough or the alternative sign disagreed. Below 4.4 means a weaker candidate passed contrast but did not meet the reference threshold. No path means a strong motion candidate lacked the required linked optical samples. The remaining tests require agreement with predicted path gain, consistency and optical level. The counts are diagnostic, not independent effects of changing each rule.

For shared-delay forward shifts, 1,244 histories stopped before the optical path could be checked, versus 174 reaching this stage without satisfying it. Under the same conditions 632 controls stopped at contrast or the 4.4 cutoff. Relaxing early motion checks risks admitting many more controls. A follow-up must compare both signs, false releases and timing on paired data.

[Disjoint counts](metrics/pulse/coherence_losses.csv) · [Gate trace](metrics/pulse/coherence_stage.csv)

```powershell
python -B -m airwatch.coherence_losses docs/metrics/pulse
$d = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.coherence_stage "$d/screen" "$d/Cadence836" Results/stage.csv --end 360 --until $until
python -B -m unittest airwatch.test_coherence_losses airwatch.test_coherence_stage
```

The first command uses the public tables. The second replay needs the original local caches and a fresh output name. It rejects confirmation batches.
