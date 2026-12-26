# How much displacement can the camera support?

In the held synthetic clips, allowing another **3.5 seconds of reports** after the first camera-supported response improved the raw estimate under a new API delay. It hurt when the reported velocity had a persistent error. Keep the first estimate visible and preserve every revision with its availability time. A better point estimate does not establish why a discrepancy occurred.

[Variable displacements](metrics/latency936/revision/test.csv) · [Fixed sizes](metrics/latency936/revision/fixed.csv) · [Clock sweep](metrics/latency936/revision/budget.csv) · [Fitted parameters](metrics/latency936/revision/model.json)

The [speed bias follow-up](VELOCITY_BIAS.md) tests when camera motion can improve the metre estimate.

## How much unobserved delay can the direction tolerate?

For a raw estimate of magnitude D, calibrated half-width R and boundary speed v, the direction becomes ambiguous when the allowed clock step reaches max(0, D − R) / v. This is a local constant-speed sensitivity calculation. It does **not** measure the real hidden latency. When the position state itself is old, even correctly matched first-receipt timestamps can agree and still be misleading.

Here the true shift is ±25 m. The first two columns count correctly signed estimates within 5 m under a new 160–640 ms API delay with an independent receiver. The last two count unshifted controls incorrectly assigned a direction under separate timing faults. Each row expands the calibrated radius by speed times the stated allowance.

| Allowed additional clock step | A320neo / 144 | DA62 / 216 | Shared queue false / 180 | State 320 ms older false / 180 |
|---:|---:|---:|---:|---:|
| 0 ms | 23 | 80 | 42 | 14 |
| 150 ms | 23 | 80 | 42 | 14 |
| 250 ms | 14 | 80 | 39 | 13 |
| 400 ms | 0 | 70 | 19 | 1 |
| 640 ms | 0 | 3 | 0 | 0 |

At 400 ms, five shifted Airbus cases still passed the directional test. None were accurate within 5 m. The median observed speeds among correctly signed responses at zero allowance were 67.7 and 37.8 m/s, respectively. Thus 400 ms alone can account for about 27 and 15 m. The families also differ in camera geometry and weather mix. This comparison cannot isolate a speed effect. Zero observed false directions in 180 paired controls does not establish a zero rate.

## Do later reports improve the estimate?

Each row uses 1,440 shifted trials with magnitudes drawn uniformly from 10–55 m, plus 720 unshifted controls. The first three results count estimates within 5 m of truth, including the correct sign, a verified optical match, no premature first response and a quiet paired control. Every missed response remains in the denominator. The final column counts unshifted first responses before imposing an extra clock allowance.

| Timing or measurement condition | Raw first | Raw +3.5 s | Ridge +3.5 s | False / 720 |
|---|---:|---:|---:|---:|
| Stable | 496 | 511 | 529 | 0 |
| New delay | 467 | 494 | 508 | 1 |
| Delay clears | 438 | 451 | 475 | 0 |
| Three-second receipt outage | 146 | 153 | 171 | 4 |
| Four source updates/s | 437 | 468 | 476 | 0 |
| Additional 150 ms RMS jitter | 182 | 201 | 210 | 6 |
| Constant ±2 m/s velocity error | 152 | 115 | 123 | 1 |
| Shared queue | 106 | 94 | 102 | 159 |
| Position state ages by 320 ms | 153 | 138 | 143 | 67 |

Under new delay, 661 shifted trials received a verified, correctly signed first response. Raw accuracy improved by **1.88 percentage points** (paired SE 0.63) and revised ridge by **2.85 points** (SE 0.76), both relative to 467/1,440. Raw median absolute error among those signed responses went from 3.02 to 2.94 m. The median time after onset of the last sample used went from 4.16 to 6.69 seconds. The scheduled final output itself requires the full 3.5 seconds of additional waiting. At +1.5 seconds the raw and ridge counts were 488 and 503.

**Do not promote ridge based on this average.** On independent seeds with exactly 15, 25 or 60 m shifts and a new delay, raw first counts were 13, 103 and 177 out of 360 each. Revised raw achieved 13, 108 and 179. Revised ridge achieved 10, 103 and 165. A simple correction that shrinks estimates near the selection threshold achieved 18, 109 and 179 at +3.5 seconds, but only 474/1,440 for variable sizes. The 60 m condition exceeds the training range.

## Design and limits

- Reuse the [position join](POSITION_JOIN.md) simulation with independent loss, asynchronous updates, repeats and 1 Hz API snapshots. Use exact position tokens with up to 2.2 s of lag carry and the [optical path and level](OPTICAL_PATH.md) rule. The camera tests whether the change agrees with delivered rays. The metre estimate comes from reports and integrated velocity. The simulation never supplies the fitter with the aircraft type, imposed displacement, actual onset or hidden delay.
- Freeze the first selected change point and its estimate. Refit the position step with generalized least squares using only released observations on the continuous optical link. Allow correlated time and position noise and shared velocity observations between adjacent integration intervals. Stop on broken continuity or unsupported motion. Retain the last usable estimate if no new fix qualifies. One event per 16-second clip. In offline scoring the last estimate is carried forward when the recording ends before the deadline. Streaming replay emits nothing beyond the last input.
- Compare uncorrected, threshold shrinkage and bounded sign-symmetric ridge. Fit on 27 seeds using 14 C172P, DA42 and B739 recordings, then calibrate on 36 other seeds from those recordings. Each uses stable, new delay and recovery. Evaluate 72 variable-size seeds and 54 fixed-size seeds on ten other recordings of A320neo and DA62. Both signs and zero share the same timing, observation noise and frames. Shift onset is two seconds before, simultaneous with or two seconds after the queue switch. Standard errors cluster all clips and both signs within each seed. These measure simulation variability on reused clips, not new-site variability.
- The calibrated multiplier uses the worst standardized miss over all responses in a paired history and all three horizons. Wrong links count as failures. Rank 756 of 838 active calibration groups targets 90% simultaneous coverage. Raw joint coverage under new delay was **340/391** active histories, falling to **85/401** under shared delay and **119/401** with old state. This is an empirical diagnostic with correlated groups. No field coverage guarantee applies.
- The CSV also includes a nominal Gaussian 90% band and that nominal band expanded by 640 ms of travel. These differ from the calibrated clock sweep above. The sweep rechecks paired control silence at each allowance, so credited successes can occasionally rise as a false control becomes ambiguous. A directional result alone does not establish spoofing or jamming.

## Replay and reproduction

The bundled synthetic recording runs without the experiment cache. Provide ordered JSON lines in the [position stream format](POSITION_JOIN.md). The default stays raw. Use `--method ridge` or `--method threshold` to compare corrections. The reported `raw_clock_margin_ms` always refers to the raw calibrated interval.

```powershell
python -m airwatch.position_stream --example diamond combined | python -m airwatch.revision_stream --id DEMO
python -m unittest airwatch.test_track_revision airwatch.test_revision_tables
```

This example first estimates −24.30 m. Its calibrated interval is [−30.18, −18.41] m. An additional unknown clock step of about 480 ms makes direction ambiguous. The nominal band expanded by 640 ms already includes zero.

To regenerate the full tables, use the verified local Cadence836 cache and a fresh output folder. Checkpoints are resumable by completed seed. Only aggregate CSVs and the portable model belong in the public results.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Revision"
python -m airwatch.revision_trials "$r/Cadence836" $d
python -m airwatch.revision_model $d "$d/model.json"
python -m airwatch.revision_report $d "$d/model.json" "$d/test.csv" --role test
python -m airwatch.revision_report $d "$d/model.json" "$d/fixed.csv" --role fixed
python -m airwatch.revision_budget $d "$d/model.json" "$d/budget.csv"
```
