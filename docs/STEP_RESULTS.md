# The average improvement hid losses when error persisted

[Precision914](metrics/precision_914/summary.csv) reconstructs the first selected-gate decisions on the earlier [development stations](RELEASE_GATE.md). The [estimation comparison](STEP_PRECISION.md) left every response time and every nonresponse intact. Each method had 48,960 scheduled opportunities. There were 41,694 raw responses, including 41,334 clean jump or block estimates. All earlier Linked results reconciled. Only the 680 underlying analytical stations vary independently within this reuse of earlier scenarios.

A success needs quiet controls and history, correct transverse direction, at most 5 m vector error and release within 2 s. Gains and losses use the same station, errors and timing as Linked.

| Method | Successes | Gained | Lost | Smaller error on clean steps | Larger error on clean steps |
|---|---:|---:|---:|---:|---:|
| Linked | 21,511 | — | — | — | — |
| After | 14,721 | 3,714 | 10,504 | 14,782 | 26,552 |
| Steady | 20,578 | 1,551 | 2,484 | 17,956 | 23,378 |
| Replacement | 17,684 | 3,093 | 6,920 | 16,773 | 24,561 |
| Mixture | 21,726 | 1,472 | 1,257 | 22,121 | 19,213 |

The mixture recovered a net 215 successes, **0.44 percentage points**. Of these, 180 came from the zero-delay comparisons. A common covariance across all cases helped less than the individual settings suggest.

| No added delay, 2,720 opportunities each | Linked | After | Steady | Replacement | Mixture |
|---|---:|---:|---:|---:|---:|
| Nominal | 2,503 | 1,921 | 2,479 | 2,304 | 2,511 |
| Fast noise | 1,731 | 1,923 | 1,407 | 1,915 | 1,837 |
| Slow 6 m noise | 2,394 | 738 | 2,394 | 1,343 | 2,369 |
| Combined errors | 2,165 | 581 | 2,222 | 1,103 | 2,128 |
| Independent replacement at 6 m | 467 | 725 | 383 | 706 | 493 |
| Replacement and scale change | 668 | 792 | 576 | 822 | 720 |

The preceding residual is valuable when it predicts the following error. Subtracting the earlier bias can be harmful once it has been replaced. A fitted step itself cannot distinguish a real shift from a sudden source change. Picking a different estimator with the aid of the true profile would use information unavailable in live traffic. The confirmation policy remains unchanged. No field reliability is implied.
