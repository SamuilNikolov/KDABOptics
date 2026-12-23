# Does reported velocity account for the movement of the reported position?

[Chord880](CHORD_VELOCITY.md) found no verified four-second Ray responses when a 10 m/s along-travel velocity change coincided with a same-sign 150 m radial position offset. One explanation is the changed distance used to scale angular motion. A separate question is whether the movement in the report itself could have come from its velocity field. Keep the two answers separate. An internally inconsistent report does not establish how the actual aircraft moved.

## What the receiver measures

Use the existing 5 Hz sequence in a common east, north, up frame. Integrate the three reported velocity components with trapezoids at packet times and subtract the displacement of the reported position from its starting point. Fit a slope to that vector series.

* **Endpoints** divides the final residual by elapsed time. It is the difference between integrated mean velocity and the velocity implied by the two reported positions.
* **Linear** fits an ordinary line with free intercept per component.
* **Correlated** fits the same line by generalized least squares. With A the lower triangular integration matrix, use covariance 9 × 0.9^(|Δt| / 0.2) + 0.25² A Aᵀ per axis. The intercept absorbs the common initial position. This is a development assumption based on the generator.

Use 20 and 35 intervals (about four and seven seconds). Compare the 3D norm to 4 and 2.5 m/s respectively as fixed research thresholds. A missing velocity or position and spacings outside 100–300 ms restart the window. A constant position shift drops out. Any displacement trajectory accompanied by its own derivative can also cancel. These are report-only measurements. Multiple views of the same data cannot corroborate each other independently.

## Development panel

Reuse Chord880's 24 clips, 12 draws per clip, packet at index 73, ± sign and matched noise. Use its 48 combinations of position and velocity change, with the same four-second Ray and Span comparisons, series and attribution labels. Compare each optical result against the earlier receipts. Audit camera identity only after estimates are final. Missing optical evidence stays in the denominator.

Add integrated motion arms for the 5 m/s side and climb changes and the 10 m/s along-travel and radial changes. After the first packet at or beyond seven seconds, accumulate the extra velocity using the same trapezoids and add that displacement to the reported position. Retain the ordinary position noise. Also change both fields according to a 200 ms delay and according to a 150 m radial shift along the changing bearing with its derivative. The radial step precedes both measured intervals. These artificial coherent histories deliberately test an ambiguity. They do not establish how an operational receiver computes velocity.

Measure the expected report-only vector by applying each contrast to the injected fields without noise. Report the actual observed vector and error including any simulator integration mismatch. Score the separate optical vector against the projected velocity perturbation as in Chord880. Use the same 2 m/s optical threshold and correct-track audit. On the shared support, count optical indications alone, report-only indications alone, both and neither. Retain the counts without confirmed optical support. Also pair against an unchanged report and the same position with unchanged velocity where available. None of these contrasts estimate operational false-alarm rates or the probability of deliberate interference.

## Reproduction

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddMinutes(30).ToString("o")
python -m unittest airwatch.test_kinematic_closure airwatch.test_closure_trial
python -m airwatch.closure_campaign "$r" --until $until --out "$r/Closure909"
python -m airwatch.closure_report "$r" --publish "$r/Closure909Tables"
python -m airwatch.check_closure
```

The campaign requires the corresponding Cadence836 observations. Publishing verifies the Chord880 receipts before creating any summary. The final check uses the archived summaries. All four integrated trajectories also have a same-position, unchanged-velocity partner, for 58 paired arms per clip and noise draw. Camera measurements always span the last 20 packet intervals. The report-only measurements cover either the last 20 or the last 35.
