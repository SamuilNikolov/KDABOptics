# Training on one recording and ranking engine pairs on the other

**The learned ranker tied a simple contrast rule on the Bucharest sunset recording.** Both recovered one additional correct pair for single-frame use. After three-frame confirmation, each produced nine correct measurements against 11 for the original. There is no evidence here to replace the confirmed tracker.

[All results and running times](metrics/rear_rank.csv) · [Ranking model](../airwatch/rear_rank.py) · [Study](../airwatch/rear_rank_study.py) · [Source credits and reviews](REAR_PAIRS.md)

## Transfer results

Each cell shows correct, wrong and withheld pairs among the same 19 reviewed exposures. Both centers must be within 10% of reviewed separation. In this study every correct automatic selection also met the 5% tolerance after local refinement.

| Ranking | Birmingham current | Birmingham confirmed | Bucharest current | Bucharest confirmed |
|---|---:|---:|---:|---:|
| Original | 17 / 2 / 0 | 15 / 2 / 2 | 12 / 7 / 0 | 11 / 2 / 6 |
| Fixed core contrast | 17 / 2 / 0 | 15 / 2 / 2 | 13 / 6 / 0 | 9 / 2 / 8 |
| Learned appearance | 17 / 2 / 0 | 15 / 1 / 3 | 13 / 6 / 0 | 9 / 2 / 8 |
| Learned score and core contrast | 17 / 2 / 0 | 14 / 1 / 4 | 13 / 6 / 0 | 9 / 2 / 8 |
| Learned appearance plus spacing | 16 / 3 / 0 | 16 / 1 / 2 | 13 / 6 / 0 | 10 / 2 / 7 |

Allowing apparent spacing into the learned ranking increased mean absolute spacing error in the Birmingham single-frame test from 3.07% to 33.34%. With three-frame confirmation that model performed best there. A favorable count on one recording can conceal large errors elsewhere. The complete pool contained an acceptable refined candidate on 18 Birmingham and 17 Bucharest reviews. That is a retrospective upper bound.

## Training and limitations

Freeze the [12 spatial candidates](REAR_PEAKS.md), [appearance features](REAR_SYMMETRY.md) and [centroid refinement](EXIT_REFINEMENT.md) before fitting. Standardize the candidate features separately inside each exposure. Fit a logistic model to the difference between each acceptable and unacceptable candidate in the training recording, giving each informative exposure equal total weight. Use a quadratic penalty of 0.10. Withhold exposures lacking either class from the ranking loss and keep them in evaluation. This leaves just 18 or 17 informative training exposures, depending on direction.

No reviewed coordinates from the test recording train its ranking coefficients. The original detector still uses a Birmingham template and both recordings informed earlier method development. These are two familiar video sequences. Training transfers between recordings here, without an independent field validation set. No absolute range, velocity or aircraft identity is inferred from these scores.

Learned ranking alone took less than 24 microseconds at the 95th percentile in this run. That excludes extraction, dense search, decoding and confirmation. All 9,948 candidates were refined to measure the best possible localization support. For deployment the selected pair alone would require refinement.

## Reproduction

```powershell
python -B -m airwatch.rear_rank_study Results/axial.sqlite Results/peaks.sqlite Results/rear-symmetry.sqlite Results/bhx.webm Results/bbu.ogv Results/rear-rank.sqlite Results/rear_rank.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_rear_rank
```

The local v1 archive preserves the six fitted models, informative training exposures, ranked choices, timing, pixel centers, per-candidate errors and confirmation flags. Join to the parent features by recording, frame and rank. The replay checks original and contrast selections against all prior frames. Independent checks reproduced 2,487 learned choices and all 456 reviewed candidate errors. No recordings, model weights or annotations are included in the published aggregates.
