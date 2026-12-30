# Ranking a displaced report against another unshifted history

**For a 25 m forward change, the horizontal score ranked the shifted history higher in 75.14% of matched pairs, compared with 66.18% for the two-coordinate norm.** All nine passages favored the horizontal score with shared age correction. All nine favored the norm when the comparison used receipt time alone. These results concern ordering within a recording. They cannot establish a probability of detection at a particular false-alarm rate.

[Fixed comparison](PROJECTION_RANK_PLAN.md) · [Aggregate data](metrics/projection_rank.csv) · [Calculation](../airwatch/projection_rank.py) · [Replay](../airwatch/projection_rank_study.py) · [Tests](../airwatch/test_projection_rank.py)

## What is compared?

A [common numerical threshold](PROJECTION_AXES.md) gave fewer forward warnings using only the horizontal image coordinate. Its unshifted score was also less likely to cross that threshold. To examine separation directly, we compared a displaced score from one history against the unchanged score from another. A higher displaced score earned one, an exact tie one-half and a lower score zero.

Both histories had to come from the same recording and time block. The shifted and unchanged comparisons in both histories had to be usable with identical contributing packet masks. We required different indices on both dimensions of the [six by sixteen timing grid](PROJECTION_ANCHORS.md). Of 95 possible other histories for a given schedule, at most 75 meet this index restriction. We kept both orderings. With no displacement, this gives a pooled fraction of exactly one-half, even when some histories have many more eligible partners than others.

In the primary condition, Guarded with shared timing, 11,102 of 15,840 scheduled history windows had matched support. A further 314 lacked a qualifying peer. The remaining 10,788 contributed 246,670 ordered pairs. These pairs reuse optical observations, simulated errors and flight paths. They cannot be treated as independent trials.

## Scores on measured image points

| Displacement | Norm | Horizontal magnitude | Vertical magnitude |
|---|---:|---:|---:|
| Unchanged | 50.00% | 50.00% | 50.00% |
| 25 m ahead | 66.18% | 75.14% | 50.62% |
| 25 m behind | 62.10% | 69.58% | 49.47% |
| 25 m right | 100.00% | 100.00% | 49.96% |
| 25 m left | 98.51% | 98.51% | 50.04% |

For the forward comparison, the horizontal score improved the ordering in 42,160 pairs and worsened it in 20,060. Neither score produced ties. The difference was 8.96 percentage points pooled over pairs and 9.08 points with equal passage weights. Omitting one passage gave 8.72–9.52 points. Omitting each aircraft seed gave 8.72–9.43 points. Giving each comparable history equal weight instead of each pair gave 73.65% for the horizontal score and 65.54% for the norm. This latter weighting need not preserve exact symmetry for unchanged reports.

With the simulated reference point replacing the measured anchor, the pooled forward fractions were 74.26% and 65.06%, respectively. This diagnostic keeps the original exposures and uses simulation truth only after track selection.

## Why report age matters

| Time assignment, 25 m forward | Norm | Horizontal magnitude |
|---|---:|---:|
| Correct nominal age | 66.24% | 75.47% |
| Shared estimate | 66.18% | 75.14% |
| Shared estimate with 100 ms additional age | 61.42% | 68.64% |
| Receipt time | 38.26% | 31.14% |

When receipt time substitutes for the measurement epoch, advancing a reported position can compensate for some of the distance traveled during the delay. A lower score for a displaced report can therefore occur systematically. The comparison of scores is paired within each timing condition. The eligible set can change across timing conditions.

These results describe a narrow range of viewing angles, simulated report errors and development recordings. The horizontal score can order two reports more reliably while still warning less frequently at five scaled units. A ranking fraction does not prescribe a cutoff, and the same-recording design does not measure discrimination across unrelated scenes.

## Reproduction

The first command checks the public table and numerical examples. The replay needs the original private archives and fresh output paths.

```powershell
python -B -m unittest airwatch.test_projection_rank
python -B -m airwatch.projection_rank_study Results/anchors.sqlite Results/axes.sqlite Results/rank.sqlite Results/projection_rank.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The pooled, history-weighted and equal-passage columns contain fractions. The changes from the norm and omission ranges use percentage points. The gain and loss columns ending in 2 record twice the credit change so that ties retain exact integer representation. Each comparison uses the same partners across scores.

The private archive preserves eligible and peerless histories, wins, ties, gains and losses for every recording, time block and schedule. Parent archives supply the masks, optical points, signed residuals and scheduling indices. An independent comparison enumerated permitted pairs directly and used squared coordinates. It checked the per-history counts for 20,021,100 pair instances across the repeated conditions and reproduced all 240 aggregate rows.
