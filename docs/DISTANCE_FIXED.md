# Can a different distance estimate help without changing alerts?

The [action network](DISTANCE.md) improved distances on its own selected candidates but missed many opportunities that the existing blend detected. This follow-up keeps the frozen blend's first decision, sign, release time and optical association throughout. It evaluates corrections to the magnitude only. They cannot rescue a missed or wrong-direction indication.

[Aggregate results and paired changes](metrics/pulse/distance_fixed.csv)

## Held results

**The neural adjustment failed to transfer to the blend's decisions.** With the guard, strict hits dropped 1.63 percentage points (paired SE 0.22) on state faults and 3.01 points (SE 0.56) on the receipt timing family. In the 40–65 m band it added 4.11 and 2.17 points. At 65–90 m, beyond the training ceiling, it lost 10.15 and 14.08 points. The true size band is unknown at decision time. This breakdown cannot be used to select a method online.

Each cell shows strict hits out of 13,440 shifts and mean absolute error in metres on the same eligible responses. The state family has 4,741 eligible responses and 421 unshifted responses out of 6,720 controls. The receipt family has 4,512 and 81 respectively. Every method retained these counts.

| Adjustment | State faults | Receipt timing |
|---|---:|---:|
| Original | 1,546 / 14.22 | 1,953 / 8.49 |
| Neural guard | 1,327 / 14.06 | 1,548 / 11.13 |
| Always | 1,283 / 14.15 | 1,419 / 11.78 |
| At most 6 m | 1,579 / 13.29 | 1,891 / 8.32 |
| Motion | 1,352 / 13.71 | 1,536 / 10.76 |
| Linear | 1,622 / 12.72 | 2,031 / 7.93 |
| Agreement | 1,432 / 13.88 | 1,728 / 9.99 |

The simpler linear scorer reduced mean error by 1.50 m (SE 0.18) and 0.56 m (SE 0.09). It gained 0.57 and 0.58 points in strict hits (SE 0.28 and 0.26). This is an exploratory alternative among several comparisons. It did not increase strict hits in either size band below 40 m. The default detector remains unchanged. Generating both families took about six minutes of wall time for 40,320 replay arms of up to 16 simulated seconds each.

## Fixed comparison

The primary guard applies the optical network's preferred adjustment only when its score exceeds the zero-adjustment score by at least 0.10. This is a score difference on the trained outputs. It is not a field probability. Compare with always taking the preferred adjustment, limiting it to ±6 m, using the motion network or linear scores, and requiring the motion and optical predictions to agree within 4 m in addition to the guard. Every adjustment retains the original direction and a minimum returned magnitude of 7 m.

Use two independent sets of timing draws on the same ten held synthetic clips. The state family repeats [seven state-age and drift scenarios](DISTANCE.md). The receipt family uses [seven transfer conditions](SCAN_TRANSFER.md) including receiver queues and changing reported speed. Each family contains 96 seeds and 20,160 histories, counting zero and both signs. Each of eight paired timing blocks crosses four continuous size bands (5–20, 20–40, 40–65 and 65–90 m) with timing before, at and after onset. The extreme size bands test extrapolation beyond the 10–65 m training range. No model was retrained or threshold retuned.

A hit requires a verified first response to a shifted observation, correct direction, error at most 5 m and no response on the paired control. Mean absolute error covers the same set of eligible responses for all methods and includes wrong directions. Paired errors are clustered by twelve-seed block. The repeated camera clips limit generalization. The adjustment comparison does not identify causes of disagreements.

## Run locally

Use the [keyed local replay](POSITION_JOIN.md). In the bundled Diamond cancellation example, the blend estimates +26.41 m for an imposed +25 m. The optical gain is 0.016, so the guard retains that estimate.

```powershell
python -m airwatch.distance_fixed --demo diamond cancellation
python -m airwatch.distance_fixed --events episode.jsonl --id TARGET
python -m unittest airwatch.test_distance_fixed
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.distance_followup "$r/Cadence836" "$r/Followup" --until $until
python -m airwatch.distance_fixed_results "$r/Followup" "$r/distance_fixed.csv"
```
