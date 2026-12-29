# Checking the engine pair before the tracker loses lock

The [next arrival](SUNSET_TRANSFER.md) tests the frozen score and scale criteria on a different recording. Both cost 34 confirmed releases there.

**Checking the apparent spacing at every measurement withheld 49 of 50 wrong full-frame pairs without losing any of the 72 confirmed pairs.** A score threshold of 0.80 withheld all 50 wrong pairs but also lost one confirmed pair. The thresholds were chosen after inspecting failures on this clip. Neither setting has been validated on new recordings.

[Complete comparison](metrics/continuous_pair.csv) · [Original review and source](RELOCK_TRANSFER.md) · [Decision code](../airwatch/continuous_pair.py)

## Same detections, different release decisions

Replay the Birmingham dusk recording from the original proposals. There are 387 opportunities per search region after the seed. Use the earlier manual labels on all 246 distinct proposals, without supplying labels to the screen. A rejected measurement does not advance the last accepted position or timer. Once the gap exceeds a second, retain the original requirement of three consecutive consistent proposals and the factor 1.25 restart gate.

| Rule with no extra outage | Central correct / wrong / uncertain | Full-frame correct / wrong / uncertain |
|---|---:|---:|
| Original restart only | 64 / 4 / 2 | 72 / 50 / 2 |
| Minimum score 0.80 | 56 / 0 / 0 | 71 / 0 / 0 |
| Minimum score 0.85 | 54 / 0 / 0 | 68 / 0 / 0 |
| Scale at every observation | 59 / 0 / 1 | 72 / 1 / 2 |
| Scale and center movement | 59 / 0 / 1 | 64 / 1 / 1 |
| Both geometry checks and 0.80 | 56 / 0 / 0 | 63 / 0 / 0 |

The scale rule requires the ratio of larger to smaller spacing to stay at or below 1.25. The extra movement gate permits a maximum displacement of either center of half the previous pair spacing during active tracking. Score cutoffs apply to every proposed pair, including restart candidates. The forced dropout repeats the earlier mask from 6.0 to 7.5 presentation seconds. The full-frame scale rule then retained 58 confirmed pairs, one wrong and two uncertain. The score threshold of 0.80 retained 57 confirmed and no other pairs.

There were no newly corrected measurements. The differences came entirely from withholding previous outputs. A correct feature pair is a judgment about two visible engine positions. It does not imply a reliable distance or a correctly identified aircraft model. The tested score cutoff benefited from prior inspection. Freeze both alternatives before another recording and measure the cost of losing correct pairs at different scales.

## Reproduction

```powershell
python -B -m airwatch.continuous_pair Results/transfer.sqlite Results/labels.csv Results/relock_transfer.local.json Results/continuous.sqlite Results/continuous_pair.csv
python -B -m unittest airwatch.test_continuous_pair
```

Use the [earlier local replay](RELOCK_TRANSFER.md#reproduce), its labels and review sidecar. The database links the verified inputs to region, scene, policy and decoded image number. Each row records elapsed seconds, dimensionless scale and motion ratios, decision, failure reason, initial release and optional review. The baseline must reproduce every original decision, including withheld proposals. The public counts separate newly issued and lost pairs of each type, including uncertain cases. The two regions and two outage conditions share one flight.
