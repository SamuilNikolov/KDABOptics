# Fitting correlation improved some errors and amplified others

[Noise915](metrics/noise_915/summary.csv) recomputed all [Precision914](STEP_RESULTS.md) development steps using the [same 18 measurements](NOISE_FIT.md) on each first response. No weights were learned from labels. The covariance alternatives reflect known simulator settings. Every candidate retains all 41,694 raw responses across the same 48,960 opportunities, with 41,334 clean step measurements. The 680 underlying station histories repeat across cases.

| Estimation method | Timely and accurate | Gained vs Linked | Lost vs Linked | Smaller step error | Larger step error |
|---|---:|---:|---:|---:|---:|
| Original Linked | 21,511 | — | — | — | — |
| Earlier four-model Mixture | 21,726 | 1,472 | 1,257 | 22,121 | 19,213 |
| Equal covariance | 21,266 | 1,949 | 2,194 | 21,154 | 20,180 |
| Best likelihood | 21,073 | 3,054 | 3,492 | 21,298 | 20,036 |
| Weighted vectors | 22,056 | 2,490 | 1,945 | 23,607 | 17,727 |
| Weighted covariance | 21,955 | 2,612 | 2,168 | 23,535 | 17,799 |
| Aligned equal covariance | 21,498 | 2,096 | 2,109 | 22,296 | 19,038 |
| Aligned weighted vectors | 22,203 | 2,611 | 1,919 | 24,481 | 16,853 |

The aligned weighted vector improved the aggregate count by 692, or 1.41 percentage points. Correcting the known exposure lag contributed 147 net successes relative to the same weighting without alignment. The 200 ms delay in the report remained unknown to the estimator.

| Condition without added delay | Linked | Aligned weighted vectors | Net change |
|---|---:|---:|---:|
| Nominal | 2,503 | 2,550 | +47 |
| Fast 3 m | 1,731 | 1,955 | +224 |
| Moderate correlation at 6 m | 877 | 1,057 | +180 |
| Higher correlation at 6 m | 1,161 | 1,174 | +13 |
| Slow 6 m | 2,394 | 2,450 | +56 |
| Scale change | 1,439 | 1,537 | +98 |
| Combined errors | 2,165 | 1,814 | −351 |
| Replacement at 6 m | 467 | 614 | +147 |
| Replacement with scale change | 668 | 681 | +13 |

Each row has 2,720 opportunities. During combined errors the weighting lost another 134 successes with a 200 ms delay. Time jitter can add variance along the motion direction, and the model also omits persistent camera errors. The aggregate improvement is insufficient reason to change the default receiver. The original confirmation results remain unchanged.
