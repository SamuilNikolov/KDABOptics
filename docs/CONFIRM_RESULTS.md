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
