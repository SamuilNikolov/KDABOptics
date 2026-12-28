# Can an irregular stream carry a camera clock?

**Counting decoded frames lost time even when positions and radio packets were held fixed.** In an irregular-output replay with a late reference outage, the ordinal clock gave 34 false directions on 1,052 usable histories. Transferring time with an independent elapsed timer gave zero on 1,028. Ordinal admitted 24 additional histories. On the 1,028 shared comparisons, the ordinal clock still produced 23 false directions.

[144 comparisons](metrics/irregular_clocks.csv) · [Clock rules](../airwatch/elapsed_transfer.py) · [Experiment](../airwatch/irregular_clocks.py) · [Previous mark study](FRAME_WITNESS.md)

## Evidence under stress

The table uses the FIFO worker and all 3,072 scheduled histories in each row. The final two columns count correctly signed shifts at the 20 m decision threshold. A bad clock means at least one time interval used in a supported history excluded its true exposure. A directional call at zero indicates apparent displacement. Missing histories cannot count as correct.

| Intervention | Rule | Usable | Bad clock | False at zero | −40 m | +40 m |
|---|---|---:|---:|---:|---:|---:|
| Regular | Ordinal | 1,064 | 0 | 0 | 1,064 | 1,064 |
| Irregular | Ordinal | 1,101 | 895 | 2 | 1,101 | 1,093 |
| Irregular | Elapsed | 1,064 | 0 | 0 | 1,064 | 1,064 |
| Reference outage | Direct pulse | 0 | 0 | 0 | 0 | 0 |
| Reference outage | Ordinal | 1,052 | 1,052 | 34 | 1,052 | 941 |
| Reference outage | Elapsed | 1,028 | 0 | 0 | 1,028 | 1,028 |
| Reference outage | Vote | 1,170 | 0 | 0 | 1,170 | 1,170 |
| Reference drift | Elapsed | 1,064 | 1,064 | 905 | 14 | 1,064 |
| Reference drift | Vote | 1,170 | 0 | 0 | 1,170 | 1,170 |
| Wall or timer reset singly during outage | Vote | 0 | 0 | 0 | 0 | 0 |
| Both reset during outage | Vote | 1,170 | 1,170 | 248 | 1,170 | 578 |
| Shared initial bias | Vote | 1,170 | 1,170 | 1,120 | 0 | 1,170 |

The extra ordinal coverage is misleading. Losing frames shortens the inferred elapsed time so the 3.2 s transfer limit admits older marks. Even without an outage, 895 of 1,101 supported histories had a bad timestamp while just two crossed the direction threshold. The small count of false directions hides this defect.

**Closer to the threshold, even correct clocks are insufficient.** With the original wall tags, 393 of 1,269 usable histories correctly signed −25 m and 1,230 signed +25 m. With irregular output and the vote, those counts were 378 and 1,140 out of 1,170. This calls for separate estimates of signed bias by passage, with held-out trajectories before any correction. No live release rule changed.

## Matched experiment

The [signed-error study](DIRECTIONAL_ERROR.md) follows the 25 m imbalance across the full five-sky grid and tests calibration on separate aircraft.

Retain the [paced study](PACED_CLOCKS.md) exact images, association, motion estimates, 1 Hz delivery and original camera and report-age noise. Each worker has four views, three processing repeats and 256 histories per view and repeat. Two views supported full comparisons. The workers share timing scenarios. This measures how timing metadata affects existing comparisons. It does **not** re-render, retrack dropped images or measure a physical variable-rate camera. There is no service deadline here.

- Keep every queried exposure on its original 30 Hz source grid. Between queries independently omit each intervening slot from the delivered count with probability 0.20. The resulting ordinal mimics a stream that renumbers retained frames. Use the original slot for the regular control. Keep the same 10 opportunities even when optical or radio data are missing.
- Per history draw an arbitrary timer origin from 20–200 s, a rate error within ±300 parts per million, and independent per-reading noise within ±0.5 ms. Simulate reference marks with ±10 ms error and 25% random loss. All continuous draws are uniform. Each of the three workers reuses the same draws, seeded by 904183 plus 100 times the processing block plus view index. An available camera observation can supply clock evidence even if the associated report was lost.
- All stress recipes use irregular output. The blackout cuts marks from 11.5 s. Apply −600 ms steps to the wall tag, timer or both at that cutoff for the reset cases. Separately, without a blackout, drift the reference forward by 100 ms per second from 6 s up to 600 ms, or give both the wall and the reference a constant +600 ms bias from startup. These deliberately severe values are test settings.
- Score late-window median interval endpoints only with at least three usable pairs in each of two windows. Preserve the original ±50 ms report-age allowance. Use the signed runway distance in meters. The mean interval width and zero-control midpoint MAE are conditional on support. The bounds describe timing uncertainty only. Optical errors can still bias the result.

## Six online rules

Wall uses the original ±20 ms exposure reading. Pulse accepts a direct ±10 ms mark. Ordinal and elapsed take the latest pulse and advance it for up to 3.2 s by retained-frame difference divided by 30 or by the independent timer difference. Ordinal adds 2 ms uncertainty per elapsed second. The elapsed timer adds 1 ms for the two readings plus 1 ms per second. Anchor uses only the first available pulse and advances it by the timer for at most 15 s, ignoring later references.

Vote uses the wall, a direct pulse if available and the first-anchor estimate. Take the smallest interval covering all pairwise intersections. With no overlapping pair abstain. The first pulse cannot vote twice on its own frame. Loss of either independent channel during an outage can prevent all decisions. A timer tied to the first pulse inherits a bad initial reference. A shared fault can make apparently separate channels agree.

## Reproduction and local data

```powershell
python -B -m airwatch.irregular_clocks Results/paced-clocks.sqlite Results/witness.sqlite Results/irregular.sqlite Results/irregular_clocks.csv
python -B -m airwatch.check_irregular
python -B -m unittest airwatch.test_irregular_clocks
```

Use fresh output names. The local version 1 database keeps 92,160 input opportunities and 442,368 treatment rows. The source metadata links back to the exact optical and packet records. Join inputs on run, draw and packet. Join treatments on run and draw. Input readings are pre-intervention seconds and counts. Availability keeps the source reason. Early and late counts distinguish insufficient support, absent counts unavailable time estimates on usable pairs, and outside counts failed time intervals. Missing estimates remain null. Do not pool repeated methods or draws as flights.

```sql
SELECT a.mode, count(*) AS shared,
       sum(b.control IN ('ahead','behind')) AS ordinal_false,
       sum(a.control IN ('ahead','behind')) AS elapsed_false
FROM outcomes AS a JOIN trials AS b USING(run,draw)
WHERE a.scene='blackout' AND b.scene='blackout'
  AND a.method='elapsed' AND b.method='ordinal'
  AND a.control!='missing' AND b.control!='missing'
GROUP BY a.mode
```
