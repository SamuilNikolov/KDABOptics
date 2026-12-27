# Measuring the first reported shift at 1 Hz

The [timestamp sensitivity study](TAG_PRECISION.md) tests this fit across 20–500 ms of simulated timing noise and repeated confirmations.

**The previous estimator could miss a shift that arrived on the newest report.** Allowing the change to occur on either end of the available motion history reduced mean absolute error from 40.22 to 4.62 m on the same 1,613 supported large shifts. This required a simulated position measurement clock with 50 ms jitter and a camera corrected using eight static references. Without those aids the change gave no clear benefit.

[Paired results](metrics/pulse/endpoint.csv) · [Original range study](AID_RANGE.md) · [Timing and camera assumptions](MEASUREMENT_AIDS.md)

## New synthetic timing draws

Each row includes 2,400 shifted histories. The frozen verified rule at its nominal 2% development setting must issue a lower limit strictly above 10 m. A supported history requires every such limit to fit the verified current displacement in the right direction, and a quiet paired control. Errors are conditional on support. The counts within 5 m include that requirement and use all 2,400 histories as the denominator.

| Measurements | Shift | Supported | Original MAE | Both ends MAE | Within 5 m before → after |
|---|---|---:|---:|---:|---:|
| Camera and position clock | 10–25 m | 283 | 4.08 m | 4.14 m | 188 → 187 |
| Camera and position clock | 25–65 m | 1,434 | 7.97 m | 3.96 m | 850 → 1,004 |
| Camera and position clock | 65–120 m | 1,613 | 40.22 m | 4.62 m | 328 → 1,014 |
| Both, clock jumps ±300 ms | 65–120 m | 1,338 | 37.50 m | 7.58 m | 186 → 573 |
| Neither extra measurement | 65–120 m | 981 | 18.36 m | 18.54 m | 176 → 171 |

For the largest band with both aids, the paired error reduction was 35.60 m (SE 0.85 m). The within-5 m rate rose 28.58 percentage points (SE 1.18). Even here, only 42.25% of all shifts were quantified within 5 m. The improvement applies to distance estimates. It leaves every lower limit, sign, first decision and false flag unchanged.

## Isolating the cause

The original motion fit considers an interior change in a contiguous history of five to twelve linked fixes. Replaying that fit reproduced the original values to better than 0.00001 m. Adding just the earliest candidate gave 37.90 m MAE in the largest band with both aids. Adding just the latest gave 6.93 m. Adding both gave 4.62 m. This indicates the newest interval accounted for most of the error reduction.

At the first crossing, the revised fit averages over possible change locations using the same correlated noise model and 35 m prior. It uses only releases through the crossing. The new point stays on the original side and at least as far as the reported lower limit. Identity and imposed shift enter scoring only. The CSV uses `both` as a measurement case for the two aids and separately as an estimate for both endpoints.

Exploratory variants include a diffuse prior (`flat`), extra correlated velocity drift with reduced timing jitter (`drift`), and the sum of residual increments (`sum`). With both aids the diffuse prior gave 4.05 m MAE on large shifts but worsened small shifts to 4.59 m. With neither aid the drift variant lowered large-shift error to 13.18 m but left 57.89 m error on the 33 supported small shifts. None is a live default.

## Replay

The earlier range study informed the design. Its 192 rows appear as `earlier`. The 240 `held` rows use 120 fresh seeds (843000–843119) on the same ten synthetic clips. Three size bands share timing, onset, camera motion, outage and velocity drift. Each condition includes an unshifted and two opposite shifted histories. Standard errors use ten paired blocks of twelve complete seeds. New timing draws do not demonstrate transfer to new aircraft or real footage.

Use the local optical cache and the completed original range archive. Use fresh output paths for new runs.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.endpoint_trials "$r/Cadence836" "$d/Endpoints" --until $until
python -m airwatch.endpoint_results "$d" "$d/endpoint.csv"
python -m unittest airwatch.test_endpoint_fit
```

The 32,400 new histories span up to 16 simulated seconds each. The first and last completed blocks were saved at 03:00:40 and 03:05:47 UTC on 27 December 2026, 5 min 7 s apart excluding the first block and scoring.
