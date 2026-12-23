# Accounting for motion recovered most of the lost precision

[Motion916](metrics/motion_916/summary.csv) revisits the same 680 synthetic analytical stations, with four interventions, nine noise settings and two delays. The 48,960 opportunities share those histories. Estimators used the same releases from the existing gate. The [procedure](MOTION_NOISE.md) changed only the two numbers describing a released step in the camera plane. Every method had 41,694 raw responses and 41,334 steps with quiet controls. The endpoint requires quiet controls, correct direction within two seconds and vector error at most 5 m.

| Estimate | Successes | Gained vs Linked | Lost vs Linked | Smaller step error | Larger step error |
|---|---:|---:|---:|---:|---:|
| Linked | 21,511 | — | — | — | — |
| [Aligned average](NOISE_RESULTS.md) | 22,203 | 2,611 | 1,919 | 24,481 | 16,853 |
| Cross | 22,697 | 2,619 | 1,433 | 25,224 | 16,110 |
| Marginal | 22,755 | 2,657 | 1,413 | 25,249 | 16,085 |
| Projected | 22,788 | 2,680 | 1,403 | 25,261 | 16,073 |
| Persistent | 22,819 | 2,648 | 1,340 | 25,427 | 15,907 |
| Guard | 22,531 | 1,993 | 973 | 25,397 | 15,423 |

Persistent improved the endpoint from 43.9% to 46.6% over Linked. It gained 774 and lost 158 against the aligned average. Modeling timing jitter in the report covariance accounts for most of this net change. The difference between Persistent and Projected is just 31 successes. These data cannot establish which generalizes better.

| Condition | Added delay | Linked | Aligned average | Persistent |
|---|---:|---:|---:|---:|
| Combined errors | 0 ms | 2,165 | 1,814 | 2,221 |
| Combined errors | 200 ms | 1,323 | 1,189 | 1,388 |
| Nominal | 0 ms | 2,503 | 2,550 | 2,550 |
| Nominal | 200 ms | 1,416 | 1,429 | 1,429 |
| Replacement at 6 m | 0 ms | 467 | 614 | 609 |
| Replacement at 6 m | 200 ms | 368 | 470 | 468 |
| All conditions | 0 ms | 13,405 | 13,832 | 14,249 |
| All conditions | 200 ms | 8,106 | 8,371 | 8,570 |

Each individual row has 2,720 opportunities and each pooled row has 24,480. Combined errors alone explain **606 of 616** net gains over the aligned average. A constant 200 ms offset remains a much larger problem than the choice of estimator. Replacing the position error process at the shift still defeats reliable quantification.

The next comparison uses Persistent as an optional development readout. Keep the original decision and its original estimate visible. The [confirmation study](CONFIRM_RESULTS.md) did not test this change. No camera footage, new stations or field measurements were added here.
