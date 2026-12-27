# Is a short camera delay worth it?

**Allowing 300 ms for independent reference bearings cut unshifted flags from 30 to 17 of 1,200** compared with the same strict agreement check and immediate processing. The paired change was −1.08 percentage points (SE 0.28). It cost 31 of the 452 supported shifts and 217 of 40,215 usable fixes. Position reports kept their original deadlines. Even with the delay the camera produced more control flags than a stable mount.

**A coherent burst of bad references broke the strict estimator.** Without extra processing time, 327 of 1,200 controls triggered under this stress. The matched uncorrected camera triggered 117 times. The burst and delay interventions were separate. This experiment cannot say whether buffering would rescue the burst case. Independent verification of the surveyed bearings is still needed.

[All aggregate results](metrics/pulse/yaw_buffer.csv) · [Six-update study](SPARSE_YAW.md) · [Impact of state age](YAW_AGE.md)

## Measured tradeoff at 1 Hz

These counts use the original joint estimate, a 2% development calibration target and a reporting cutoff strictly above 10 m. Each affected group contains at least one excessive claim in the control or either shifted history. The usable fixes column counts eligible projections across all three arms.

| Reference policy | Controls flagged / 1,200 | Affected groups / 1,200 | Supported shifts / 2,400 | Within 6 s | Usable fixes |
|---|---:|---:|---:|---:|---:|
| Stable camera | 0 | 3 | 387 | 261 | 40,234 |
| Uncorrected yaw | 117 | 188 | 475 | 371 | 40,126 |
| Consensus | 41 | 60 | 450 | 328 | 40,228 |
| Retain | 36 | 50 | 429 | 316 | 40,219 |
| Strict | 30 | 45 | 452 | 343 | 40,215 |
| Wait 150 ms | 23 | 38 | 437 | 325 | 40,221 |
| Wait 300 ms | 17 | 30 | 421 | 309 | 39,998 |
| Strict with blackout | 38 | 55 | 457 | 347 | 40,214 |
| Strict with burst | 327 | 368 | 419 | 351 | 40,180 |

Compared with the previous six-update consensus, waiting 300 ms with the stricter rule reduced control flags by 2.00 points (SE 0.28) and reduced support by 1.21 points (SE 0.41). The separately [retrained estimator](OPTICAL_FAULTS.md) had zero control flags at both wait times but supported only 56 and 55 shifts. In the burst condition it still flagged 225 controls. No policy has been enabled by default.

## How the comparison works

All reference methods use eight synthetic matches sampled every third exposure with 30 ms delivery, independent 70% loss and two contaminated directions per update before dropout. At the same time as the hidden 100–750 ms age increase, the camera undergoes a ±0.25° pointing change. There are no actual roof measurements in this benchmark. The reference identities and survey directions are assumed known.

* **Consensus** uses the [previous six-update agreement rule](SPARSE_YAW.md) with a 250 ms expiry. **Retain** changes only the lifetime to 1.2 s. All policies fall back to zero correction if no estimate is current.
* **Strict** requires seven readings within 0.075° of the pooled median, at least 60% of available readings, four distinct sites, three timestamps and support in the last two updates. Use up to ten updates in the preceding 950 ms and retain the estimate for 1.2 s. The correction is the median of the agreeing readings.
* **Wait** uses strict consensus with a fixed 150 or 300 ms processing window after exposure. Only matches delivered by the end of that window can contribute. The original exposure timestamp stays fixed. Deliver the corrected image at the later of the original arrival or the end of the window. Keep the original report deadlines and let the association algorithm lose coverage if imagery is late.
* **Blackout** removes all reference observations for a second centered on the step. **Burst** corrupts six of eight directions instead of two for 800 ms. Both use strict consensus without a processing delay.

The 120 new timing seeds share ten held synthetic clips. Each condition and draw includes a matched control and both initial shift directions. Shift sizes are uniform from 10 to 65 m with starts within three seconds either side of the timing change. The [same scoring rules](LANDMARKS.md#scoring) apply. Standard errors use ten paired blocks of twelve timing seeds. Reuse of the same clips and a single abrupt pointing change limit transfer. A longer hold can fail if the camera rotates continuously.

## Replay

Use the local optical cache and fresh output names.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.yaw_buffer_trials "$r/Cadence836" "$d/YawBuffer" --until $until
python -m airwatch.yaw_buffer_results "$d/YawBuffer" "$d/yaw_buffer.csv"
python -m unittest airwatch.test_yaw_buffer airwatch.test_sparse_yaw
```

The 32,400 histories each last up to 16 simulated seconds. Saved blocks spanned 02:33:32 to 02:39:30 UTC on 27 December 2026, 5 min 58 s excluding the first block and analysis.
