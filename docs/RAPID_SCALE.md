# Reacting to changing report noise

The [long control runs](OPTICAL_STARTUP.md) showed a failure after successful calibration. Switching position noise between 3 and 6 m every 30 seconds produced 266 false episodes over 20.67 simulated hours even with the earlier roughness method. The earlier estimate intentionally excluded recent packets. A new comparison measures how much detection sensitivity is lost by responding to sudden changes in report quality.

## Candidate rules

The underlying two-second optical residual, ±250 ms timing allowance, four-scale radius, 5 Hz report rate and two consecutive measurements are unchanged. All methods share one geometry estimate. A gap, invalid measurement, camera move or broken link clears all histories.

For each consecutive triple of positions, compare the middle report to a time-weighted interpolation of its neighbors. Divide the norm of that deviation by the median radius expected under the assumed correlated 3 m error model. The recent estimate Q takes the median of up to ten triples, requiring six. The current packet contributes. R is the older, delayed trajectory roughness factor. Both factors are constrained to [1, 4]. The peak P is the larger of Q and the previous peak minus 0.05 per report, with a floor of one.

| Method | Radius multiplier relative to nominal |
| --- | --- |
| Nominal | 1 |
| Roughness | R, or abstain until ready |
| Sustained | R, or 2 until ready |
| Fast | Larger of R and Q. Missing R contributes 1, missing Q contributes 2 |
| Peak | Larger of sustained and P |
| Buffered | 1.15 times peak, capped at 4 |

A single abrupt shift affects two triples. A noisy sequence or a real maneuver can affect many. Including recent measurements makes the rule responsive, but a genuine discrepancy might raise its own threshold. The unchanged and modified trials must be compared together. A reduction in false episodes alone is insufficient.

## Local protocol

Run after Startup853 and RecordedStartup854. Rapid858 checks six policies on all 900 analytical control circuits. Rapid859 uses 24 fixed synthetic camera recordings, 12 report draws and ten cases. Neither uses a new holdout. Both reproduce the two original reference policies. Each recorded policy that releases immediately must retain the nominal optical support and point estimates. Delayed methods can lose exposure.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.rapid_campaign controls "$r" "$r/Rapid858" --until $until
python -m airwatch.rapid_report controls "$r" "$r/Rapid858" --publish "$r/Rapid858Tables"
python -m airwatch.rapid_campaign recorded "$r" "$r/Rapid859" --until $until
python -m airwatch.rapid_report recorded "$r" "$r/Rapid859" --publish "$r/Rapid859Tables"
```
