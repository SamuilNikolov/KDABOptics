# Does a reported displacement still exist?

**A detector trained on persistent shifts kept making claims after a temporary shift ended.** Even with the independent position clock and surveyed camera, the original verified rule reported a shift above 10 m after clearance in 912 of 2,400 brief-shift histories. With an added clock jump that rose to 1,056. The same rule gave a wrong direction after a reversal in 803 of 7,200 reversal histories across three clock conditions.

**Requiring agreement with the current optical projection helped.** An exploratory intersection of the current projection and motion since two early fixes reduced post-clearance claims to four across 4,800 histories. No reversal history had a wrong-direction claim after reversal. It also lost sensitivity. On ordinary persistent shifts the original rule supported 1,016 histories and the intersection supported 335 of 2,400.

[All results](metrics/pulse/aid_cycle.csv) · [Frozen allowances](metrics/pulse/aid_cycle.json) · [Measurement design](MEASUREMENT_AIDS.md)

## Tradeoff across nine conditions

Use the 2% development calibration and report only directional lower limits above 10 m. Each row has 21,600 shifted histories, 10,800 controls and 1,200 matched groups. Within 5 m requires an accurate initial point estimate plus a supported history. The affected group count includes any overstatement on any arm or condition.

| Rule | Supported | Within 5 m | Controls flagged | After clearance | Wrong reversal sign | Affected groups |
|---|---:|---:|---:|---:|---:|---:|
| Original verified | 3,869 | 1,656 | 228 | 1,968 | 803 | 788 |
| Stress verified | 3,314 | 1,274 | 0 | 1,167 | 335 | 574 |
| Stress learned ray | 3,462 | 532 | 3 | 43 | 0 | 66 |
| Recalibrated verified | 567 | 0 | 0 | 0 | 0 | 3 |
| Two early fixes | 324 | 0 | 0 | 5 | 0 | 23 |
| Current ray | 2,060 | 46 | 18 | 8 | 0 | 10 |
| Learned current ray | 2,402 | 225 | 3 | 3 | 0 | 12 |
| Intersection | 2,949 | 1,168 | 0 | 4 | 0 | 27 |

The intersection supported 13.65% of shifted histories, up 11.03 percentage points versus recalibrating the verified step rule on the same challenge (paired SE 0.63). Mean absolute error among its supported histories was 9.42 m. It still exceeded the true displacement in 39 shifted histories. Affected groups reached 2.25%, above the nominal target, or 31 of 1,200 if counting every positive limit. The original and stress rules used the earlier calibration. Changes between them and the intersection reflect both a new estimator and a new calibration panel.

The intersection was selected after comparing alternatives. It is not a deployment recommendation. The no-control-flags result masks a limitation. The method needs enough earlier observations for a local baseline. With missing timestamps on a persistent shift it supported only 70 of 2,400.

## How it works

The simulator uses [both measurement aids](MEASUREMENT_AIDS.md) with the same velocity bias changes, receiver outage and hidden age variation. Ordinary timing has a 50 ms simulated measurement clock. Test four spatial profiles with that clock, three with a ±300 ms clock step and two with missing timestamps. A step lasts until the end. A gradual shift grows over five seconds. A brief shift disappears after three seconds. A reversal switches from the injected displacement to its negative after three seconds. The jump cases omit gradual growth. The missing cases cover the step and reversal.

For each eligible current view, integrate the reported velocities by the trapezoid rule over up to twelve contiguous linked positions. Subtract integrated travel from observed progress along the current direction. Stop at a link change, a gap outside 0.25–3.25 seconds, an ineligible projection or a direction cosine below 0.94.

* Single uses the oldest available reference with at least two earlier fixes. Pair averages the residuals relative to the oldest two with at least three earlier fixes. Both require sign agreement with the current optical projection. Allow also subtracts 300 ms of travel.
* Intersection uses the smaller of the pair magnitude and the current optical magnitude. Its scale combines 4 m, 70 ms of travel and 0.8 m/s over the history span in quadrature. This is a calibrated noise scale. Neither early position is guaranteed to be correct.
* Fit pair and fit ray train upper quantile allowances on the earlier 34 features plus span, continuity, residual magnitude, disagreement and scale terms. Ray, verified and match recalibrate the corresponding original statistics.
* Fixed and stress rows retain the earlier models unchanged. Recalibrated and new rules use the maximum excess over every release, all signs and nine conditions per development group. Fit on the first 24 development seeds, calibrate on a separate 24, both with 14 training clips. The 120 held seeds reuse ten synthetic clips. Paired standard errors use ten blocks of twelve seeds.

All rules score the current released payload, including when the imposed error returns to zero. Count each history once even if multiple obsolete statements occur. The current amount is used only for scoring and training. Neither shift onset nor reversal time is given to inference.

## Replay

Use new output paths and the local optical cache. Omit `--freeze` to reuse the published parameters.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.aid_cycle_trials "$r/Cadence836" "$d/AidCycle" --until $until
python -m airwatch.aid_cycle_results "$d/AidCycle" "$d/aid_cycle.csv" --freeze "$d/aid_cycle.json"
python -m unittest airwatch.test_aid_cycle
```

The first and last completed blocks were 02:45:09 and 02:51:20 UTC on 27 December 2026, 6 min 11 s apart excluding the initial block and analysis. The 32,400 held histories span up to 16 simulated seconds each.
