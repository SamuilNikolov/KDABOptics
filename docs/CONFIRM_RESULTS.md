# Prospective comparison of first discrepancy measurements

The [protocol](RELEASE_CONFIRMATION.md) and [exact selection](CONFIRM_903_904.json) were committed at `d502e54` before the first new draw. The selected rule is `cautious14_raw18`. It retains sustained indications and requires a current disagreement of 18 m on the short branch. [Development ranking](RELEASE_GATE.md) used earlier data. The following measurements use new simulated measurement histories on analytical bearings. They do not include a visual detector, association uncertainty, pixel resolution, weather or real flights.

## Unchanged trajectories

[Confirm903](metrics/confirm_903/summary.csv) contains 4,500 simulated circuits across 15 error profiles and five fixed trajectories, 60 repeats of each combination. Each method saw the same 16,740,000 scheduled packets, of which 16,607,400 were paired. Each profile contributes 62 scheduled hours. Treat the pooled 930 hours as scenario exposure. Profiles can reuse the same underlying draws.

| Policy | Starts | Circuits affected | Active packets | Worst profile, starts/hour | Highest profile active fraction |
|---|---:|---:|---:|---:|---:|
| Angle60 | 182 | 167 | 490 | 1.323 | 0.0162% |
| Cautious14 | 288 | 246 | 597 | 1.677 | 0.0170% |
| Selected | 56 | 53 | 113 | 0.306 | 0.00323% |

The selected policy stayed within both scheduled control limits on these draws. Its worst rate occurred when the error source and scale changed together, with 19 starts in 62 hours. The highest active fraction was 36 active packets out of 1,114,500 paired packets during scale switching. The prespecified limits apply to profiles pooled across circuits. Within individual trajectory and profile combinations the largest observed rate was 5 starts in 10 hours on the DA42 with simultaneous scale and source changes.

| Error setting | Angle60 | Cautious14 | Selected |
|---|---:|---:|---:|
| Nominal | 0 | 0 | 0 |
| Alternating scale | 39 | 40 | 13 |
| Independent replacement at 3 m | 0 | 2 | 0 |
| Independent replacement at 6 m | 58 | 104 | 15 |
| Replacement plus alternating scale | 82 | 101 | 19 |

These five rows are an excerpt. The [complete table](metrics/confirm_903/summary.csv) includes the other ten settings and every aircraft. Of the selected policy's 56 starts, 36 came from jumps, 17 from blocks and three from sustained levels. Independent replacement at 6 m and replacement with alternating scale accounted for 34 starts. A quiet nominal result alone would have hidden this sensitivity. No upper confidence limit on a field false-alarm rate follows from this test.

All 4,500 receipts and the locked plan were checked before publication. The [control manifest](metrics/confirm_903/manifest.json) identifies the source versions, receipt digest and table hash. The separate displacement panel evaluates the third screen on radial-only shifts and the paired sensitivity comparisons.

## First displacement estimate

[Confirm904](metrics/confirm_904/summary.csv) used 1,600 scheduled circuit stations and 1,620 turning passes. The same [station](metrics/confirm_904/stations.csv) contributes to multiple methods, profiles, delays and interventions. All 3,220 job receipts and 3,303,720 comparison outcomes reconciled. The worst raw response rate on a 150 m radial-only shift was **24/1,620 (1.48%)** for the selected rule, under combined errors with 200 ms delay on turning passes. The rule therefore met all three observed screens. A quiet radial test reflects a limitation of transverse evidence. It cannot verify the reported range.

Counts are reference → selected. Brackets are the [simultaneous 95% bounds](metrics/confirm_904/precision.csv) on the change in percentage points. The first five rows require a clean first response within two seconds, positive dot product with the observable target and at most 5 m transverse error. For the last row a smaller raw count is preferred.

| Locked contrast | Circuits, n = 1,600 | Turning passes, n = 1,620 |
|---|---|---|
| Nominal, lateral 25 m | 1,183 → 1,275 [+2.41, +9.02] | 1,140 → 1,267 [+4.04, +11.55] |
| Fast noise, lateral 25 m | 200 → 608 [+20.71, +30.01] | 188 → 430 [+11.01, +18.73] |
| Scale doubles, vertical 25 m | 764 → 857 [−0.88, +12.43] | 804 → 927 [+0.67, +14.42] |
| Combined errors and 200 ms delay, sloped 25 m | 870 → 800 [−9.20, +0.50] | 652 → 594 [−8.79, +1.67] |
| Source and scale change, lateral 25 m | 289 → 372 [+0.44, +9.87] | 251 → 364 [+2.08, +11.79] |
| Source replacement at 6 m, radial 150 m | 36 → 11 [−3.17, +0.001] | 22 → 5 [−2.36, +0.12] |

The circuit radial upper limit is about +0.00058 points. Neither radial contrast excludes zero. The two sloped comparisons lost successes on these draws, with both intervals also spanning zero. The fast-noise changes improved materially but only 38.0% and 26.5% of scheduled opportunities met the accuracy criterion.

### Descriptive differences by magnitude

| Shift | Opportunities | Angle60 successes | Selected successes | Selected correct direction by 2 s |
|---|---:|---:|---:|---:|
| 10 m | 115,920 | 3,434 | 1,117 | 4,841 |
| 15 m | 115,920 | 16,408 | 9,592 | 22,028 |
| 25 m | 231,840 | 62,533 | 74,823 | 137,967 |
| 50 m | 115,920 | 48,957 | 58,478 | 114,496 |
| 100 m | 115,920 | 49,014 | 57,910 | 115,790 |

The 25 m row pools lateral, vertical, oblique and sloped shifts. Other rows pool lateral and vertical. Both delays and all nine measurement conditions count equally within each family. At 25 m, the paired comparison gained 22,815 and lost 10,525 accurate responses. At 15 m it lost 8,400 and gained only 1,584. The higher threshold suppresses smaller changes. Even at 100 m a near-universal correct direction did not translate to a precise estimate of the vector.

See [the secondary size comparison](RESPONSE_LEVELS.md), [geometry subgroups](metrics/confirm_904/subgroups.csv) and [source manifest](metrics/confirm_904/manifest.json). Verify both prospective panels with `python -m airwatch.check_confirmation`.
