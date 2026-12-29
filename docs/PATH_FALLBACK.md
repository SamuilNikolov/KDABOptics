# Should we use an older camera fit when the latest one fails?

**With sparse independent timing, falling back to the recorded path recovered 189 of 26,880 post-change comparisons.** This added 18 confirmed +25 m shifts. All 18 came from the same simulated Diamond DA62 passage. Requiring both camera estimates to agree where possible reduced false alarms at +15 m, mostly on one crossing flight. These results do not justify changing the live rule.

[Paired counts](metrics/fallback.csv) · [Combining estimates](../airwatch/path_fallback.py) · [Experiment](../airwatch/fallback_study.py) · [Source timing](EPOCH_PATH.md) · [Confirmation rule](DISTINCT_REPORTS.md)

## Compare methods at each report

The [continuous replay](ROLLING_EVIDENCE.md) includes 13 scheduled reports per history with an unannounced 500 ms increase in position age at opportunity seven. Replay both optical estimates from the beginning, including six earlier opportunities. Use a maximum wait of 50 ms for the camera fit. The decision logic receives no change marker. Every usable report gets just one vote, since the fits come from the same imagery.

* **Projection** carries the latest completed camera state backward to the estimated position epoch.
* **Path** interpolates the historical camera track around that epoch. An incomplete bracket cannot vote.
* **Fallback** uses projection if available and path otherwise.
* **Average** uses the mean of corresponding interval endpoints when both are available.
* **Envelope** uses the lowest lower bound and highest upper bound. A direction is decisive only when every available interval is fully on that side of the 20 m threshold. Average and envelope use a lone surviving estimate if needed.

Each vote needs three available comparisons in the trailing five opportunities. Confirm with two agreeing distinct votes in three opportunities, including the current one, with no intervening contradiction. Missing, uncertain and in-band decisions remain separate. A wrong decision after a ±25 m shift includes a confirmed in-band result. A false direction at ±15 m is an out-of-band confirmation.

## Where gains and costs came from

Each scenario has 3,840 histories across five KDAB passages, three skies and the same 256 timing and spatial error draws. Independent timestamps are absent on 40% of opportunities in expectation. Each count is the number of histories with at least one such confirmation in the seven post-change opportunities.

| Method | +25 m confirmed | +25 m any wrong | −25 m confirmed | −25 m any wrong | False at +15 m | False at −15 m |
|---|---:|---:|---:|---:|---:|---:|
| Projection | 2,142 | 90 | 1,929 | 314 | 247 | 40 |
| Path | 2,014 | 92 | 1,916 | 260 | 223 | 45 |
| Fallback | 2,160 | 91 | 1,965 | 314 | 247 | 41 |
| Average | 2,135 | 97 | 1,971 | 309 | 243 | 41 |
| Envelope | 2,069 | 83 | 1,924 | 261 | 195 | 34 |

Of the 189 comparisons recovered by fallback, 103 lacked a current fit and 86 lacked a recent frame. At +25 m, fallback increased correct raw packet votes from 8,405 to 8,457 and incorrect votes from 241 to 313. The number of histories with a correct confirmation and no wrong decision rose from 2,124 to 2,140. Using the envelope removed 52 false +15 m confirmations, 51 of them on the crossing. It lost 89 correct +25 m confirmations and gained 16. On the raised approach the +25 m count fell from 57 to 32 of 768. These are repeated simulations of a small number of trajectories.

All five rules gave zero confirmed false directions at zero shift with sparse independent timestamps. With a shared stale clock, projection gave 611, fallback 619 and envelope 594. Neither agreement nor historical interpolation independently verifies position time.

## Reproduce and audit

Use the same local archives as KD-458, KD-459 and KD-463 and a future UTC cutoff.

```powershell
python -B -m airwatch.fallback_study Results/rolling.sqlite Results/rotating.sqlite Results/paced.sqlite Results/epoch-path.sqlite Results/confirm.sqlite Results/fallback.sqlite Results/fallback.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_path_fallback
```

The version 1 archive checks both sets of post-change bounds against the prior archive to 0.00000001 m and every original projection vote and confirmation against KD-463. It keeps 199,680 records in `bounds` with separate failure reasons and unshifted endpoints, plus 844,800 matched method histories. Join packet details to the original replay on `id,draw,j`. Use `results` to group by configuration, sky, clock, event, shift and method. The first two bytes in each [encoded sequence](ROLLING_EVIDENCE.md#reproduce-and-analyze) are before the change. For example, the following counts forward confirmations across weather and draws within each passage.

```sql
SELECT config, method, shift_m,
       SUM(instr(substr(CAST(two_of_three AS TEXT),3),'A') > 0) AS forward_histories
FROM results
WHERE clock='sparse' AND ((shift_m=15 AND event='inside') OR (shift_m=25 AND event='onset'))
GROUP BY config, method, shift_m
```

In the CSV, `usable` counts estimates before the trailing coverage gate. The four packet outcome columns include the gate and partition all post-change opportunities. `midpoint_mae_m` measures the absolute difference between the estimated displacement midpoint and the applied shift over usable reports. Its value is unchanged by an additive shift and the denominator can vary by method. Paired changes in confirmation use projection as the reference. Median times are conditional on confirmation. No camera frame, individual report or timing history is published.
