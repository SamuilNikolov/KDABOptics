# Sustained direction as a second source of evidence

The [memory comparison](MEMORY_SCALE.md) narrowed uncertainty for some short-lived errors. It also introduced false responses in other conditions. Persistent873 keeps Peak's interval and immediate two-vote response unchanged. It separately checks for prolonged disagreement in one direction, even when Peak still includes zero. A secondary indication does **not** justify narrowing the reported uncertainty interval.

## Candidate logic

All secondary rules require 11 or 21 consecutive reports above the nominal position threshold, roughly two or four seconds of votes at 5 Hz. Every vote uses an overlapping two-second optical mean. Compare the closest residual after allowing ±250 ms of timing change with the most recent such residual in the instantaneous camera plane. Every normalized dot product must reach 0.75. These are moving right and up coordinates. They do not imply a fixed geographic direction. Reset on insufficient measurements, broken history or a vote below nominal.

| Variant | Continuous nominal votes | Additional votes required in that window |
|---|---:|---|
| Nominal11 | 11 | None |
| Nominal21 | 21 | None |
| Moderate11 | 11 | ≥7 Moderate |
| Moderate21 | 21 | ≥12 Moderate |
| Screened11 | 11 | ≥5 Screened |
| Strict11 | 11 | ≥5 Strict |

The additional policy must also vote on the current packet. All variants retain Peak's original alerts. The Fast and Peak baselines must match every prior episode and active count from the 900 Memory870 circuits.

## Joint stress protocol

Six additional analytical conditions use the same circuit clocks and standard-normal innovations for another 600 runs. The optical tracks are continuous and independent of report changes. Each actor uses a complete circuit in its local time coordinates. Recover the standardized innovations from the matched 3 m, correlation 0.9 position process before applying the requested covariance at the actual uneven packet times.

| Condition | Per-axis noise | Correlation at 200 ms | Extra sampling jitter |
|---|---:|---:|---:|
| Quick6 | 6 m | 0.4 | None |
| Middle6 | 6 m | 0.65 | None |
| Long3 | 3 m | 0.975 | None |
| Long6 | 6 m | 0.975 | None |
| Timed6 | 6 m | 0.9 | 40 ms |
| Timed quick6 | 6 m | 0.4 | 40 ms |

Jitter is a common paired Gaussian draw clipped to ±120 ms and applied only to sampling the reported trajectory. All stress cases are controls without a deliberate spatial shift. They are deliberately synthetic development assumptions.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.persistent_campaign "$r" "$r/Persistent873" --until $until
python -m unittest airwatch.test_persistent_support airwatch.test_stress_noise
```

Archive and independently verify the circuit tables after completion.

```powershell
python -m airwatch.persistent_report "$r" "$r/Persistent873" --publish "$r/Persistent873Tables"
python -m airwatch.check_persistent
```
