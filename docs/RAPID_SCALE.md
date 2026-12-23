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

## Long synthetic controls

[Rapid858](metrics/rapid_858/summary.csv) contains 5,400 comparisons across 900 analytical circuits. Each entry counts false response episodes in 20.67 simulated hours of that condition. All policies reuse the same simulated inputs. The [circuit rows](metrics/rapid_858/circuits.csv) retain activity and cluster counts.

| Condition | Nominal | Roughness | Sustained | Fast | Peak | Buffered |
|---|---:|---:|---:|---:|---:|---:|
| Matched | 10 | 6 | 6 | 2 | 2 | 0 |
| Larger noise | 3314 | 11 | 11 | 10 | 5 | 0 |
| Switching noise | 1571 | 266 | 266 | 18 | 7 | 0 |
| Interrupted with noise | 3204 | 15 | 15 | 31 | 2 | 0 |
| Combined | 1761 | 206 | 206 | 23 | 5 | 1 |
| Rough bearing | 29 | 24 | 24 | 12 | 12 | 0 |

Fast reduced the switching rate from 12.87 to 0.87 episodes per hour relative to roughness, but more than doubled the count with interrupted noisy reports. Peak retained 90% exposure on interrupted controls, compared with 71% for roughness, and reduced switching to 0.34 episodes per hour. Buffered had only one episode across the nine conditions. These are development controls with repeated trajectories and assumed association. Zero events gives no guarantee about a new environment. Run `python -m airwatch.check_rapid controls` to reconcile the tables with Startup853.

## Recorded synthetic sensitivity

[Rapid859](metrics/rapid_859/summary.csv) has 17,280 window and rule comparisons. Entries count paired, verified first optical responses out of 288 windows per case. Delay is conditional on a paired 25 m lateral detection. A response to a vertical shift need not identify the vertical component or its sign. Check sign separately with the [elevation study](ELEVATION.md).

| Rule | 25 m lateral | Within 2 s | Median delay | 10 m lateral | 10 m vertical | 2 m/s drift |
|---|---:|---:|---:|---:|---:|---:|
| Nominal | 288 | 211 | 1.27 s | 173 | 249 | 251 |
| Roughness | 266 | 183 | 1.44 s | 113 | 198 | 208 |
| Sustained | 287 | 198 | 1.45 s | 115 | 199 | 211 |
| Fast | 288 | 204 | 1.48 s | 127 | 215 | 229 |
| Peak | 287 | 195 | 1.65 s | 91 | 171 | 197 |
| Buffered | 283 | 173 | 1.85 s | 31 | 87 | 148 |

Fast retained every 25 m lateral response while reducing false episodes in the switching controls. Peak reduced interruptions with noisy reports from 31 false episodes to 2, at the cost of 36 fewer paired 10 m lateral detections than Fast. Buffered missed 257 of 288 smaller lateral changes. No rule triggered on the short unchanged noisy clips. Longer analytical controls expose failures absent in the short examples. Keep Fast and Peak separate for prospective testing, with nominal as a sensitivity reference. These reused development clips cannot establish a field operating threshold.

Run `python -m airwatch.check_rapid recorded` to check the archive against RecordedStartup854.
