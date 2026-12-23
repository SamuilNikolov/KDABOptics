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

## Directional sensitivity protocol

Sustained874 uses 320 development stations and the original [Dose866](DIRECTIONAL_SENSITIVITY.md) sampling and noise settings. The six additional stress settings use the same observation geometry, nominal camera noise and no extra 200 ms delay. The four directional sweeps are vertical, instantaneous lateral, fixed horizontal at the initial azimuth and fixed at +45° relative to that azimuth. Each uses 13 magnitudes between 3 and 150 m. There is also one control with no spatial change and one 150 m displacement remaining along the full three-dimensional ray. This gives 5,120 paired sets of 54 scenarios and eight policies.

Every original Fast and Peak first response, first error and sign must match the corresponding reference. A paired sign requires no early alarm, a quiet zero-shift counterpart and alignment of the first transverse estimate with a rolling target of at least 0.1 m. Additional indications do not change the Peak region. They cannot be interpreted as a positive lower bound when that region still covers zero.

The comparison distinguishes three errors.

- At the first response, compare the measured mean with the true transverse vector averaged over exactly the same packets.
- At the same response, compare that mean with the current injected transverse component. This measures how much the rolling estimate lags a step.
- Update the estimate at the first report at least 2.2 seconds after that response. Compare with the current injected vector again. Keep that update even if the alert clears. Report missing updates beyond the end of observation. Compare errors on identical eligible follow-up pairs to avoid censoring bias.

Each delay refers to the following 30 Hz camera exposure. Rendering, inference and transport are excluded. A continuous optical link is assumed and no reference is used in forming the measurements or selecting the alert.

```powershell
python -m airwatch.sustained_campaign "$r" "$r/Sustained874" --until $until
python -m unittest airwatch.test_sustained_grid airwatch.test_sustained_trial
```

The `secondary` count identifies paired signed first responses with no simultaneous Peak indication. `initial_matched` and `follow_error` use exactly the same signed responses with enough remaining time, regardless of later alert status.

```powershell
python -m airwatch.sustained_report "$r" "$r/Sustained874" --publish "$r/Sustained874Tables"
python -m airwatch.check_sustained
```

## Persistent873 results

The largest failure occurred when report errors were slow. Peak indicated a false mismatch on **all 100 Long6 circuits**, for 35,537 of 371,500 eligible packets (9.57%). There were 2,586 separate episodes and 1,608 clusters at a ten-second separation between episode starts. With the same 6 m standard deviation but 0.9 correlation, Peak had five episodes. At 0.975 correlation even 3 m errors caused 41 episodes across 26 circuits. A fast estimate of local roughness cannot identify the size of a slowly varying bias from consecutive increments alone.

| Control | Fast | Peak | Nominal11 | Nominal21 | Moderate21 | Strict11 |
|---|---:|---:|---:|---:|---:|---:|
| Matched | 2 | 2 | 3 | 2 | 2 | 2 |
| Larger noise | 10 | 5 | 1,168 | 200 | 13 | 5 |
| Interrupted noisy | 31 | 2 | 1,009 | 148 | 3 | 2 |
| Combined | 23 | 5 | 473 | 60 | 13 | 5 |
| Timed6 | 6 | 4 | 1,166 | 197 | 21 | 11 |
| Long3 | 42 | 41 | 41 | 41 | 41 | 41 |
| Long6 | 2,787 | 2,586 | 2,514 | 2,559 | 2,654 | 2,694 |

Counts are false episodes per 20.67 hours of analytical simulation **for each row**. The 12,000 comparisons share five trajectories with 20 coupled repeats. The optical measurements are generated bearings. Exposure includes unobserved periods during interruptions. Neither the conditions nor the methods provide independent hours.

Longer nominal voting can join distinct episodes. For Long6, Nominal11 had fewer starts than Peak but increased active packets from 35,537 to 41,376. Comparing episode totals alone would reward this increase in false evidence. Strict11 preserved Peak's packet totals in several settings and more than doubled them under Timed6. No additional rule can remove existing Peak responses by design. The [joint change experiment](JOINT_CHANGE.md) tests a separate absolute error allowance and a distinct transient criterion.

[All conditions and rates](metrics/persistent_873/summary.csv) · [Per-circuit counts](metrics/persistent_873/circuits.csv) · [Checksums](metrics/persistent_873/manifest.json)

## Sustained874 results

The 2,211,840 analytical comparisons reuse 320 stations. The table shows paired signed responses to an instantaneous 25 m lateral step without an added clock shift. All denominators are 320, including contaminated controls.

| Condition | Peak | Fast | Nominal11 | Nominal21 | Moderate21 | Strict11 |
|---|---:|---:|---:|---:|---:|---:|
| Short memory, 3 m | 7 | 17 | 284 | 274 | 253 | 209 |
| Quick6 | 0 | 0 | 284 | 265 | 247 | 231 |
| Larger noise, 6 m | 204 | 221 | 218 | 257 | 209 | 204 |
| Long6 | 174 | 158 | 167 | 174 | 174 | 174 |

Longer agreement helps under short memory. Nominal11's median delay was 3.07 seconds in both the short-memory and Quick6 conditions. Under larger noise Nominal11 left only 250 quiet pairs, compared with 319 for Peak. It also produced 1,168 false episodes in the corresponding full-circuit experiment. Long6 left just 196 quiet pairs for Peak. A simple extension of voting time cannot handle all these error processes.

### Quantification after a level response

For matched noise, use only the Peak responses that reached a follow-up at least 2.2 s later. Both errors use the current injected transverse vector at their respective report times. The count meeting a 5 m error budget is computed on the same pairs for both estimates.

| Lateral step | Signed | Followed | Median initial error | Median later error | Within 5 m, initial → later |
|---|---:|---:|---:|---:|---:|
| 10 m | 91 | 79 | 4.15 m | 3.52 m | 53 → 57 |
| 25 m | 286 | 285 | 6.83 m | 3.26 m | 90 → 226 |
| 50 m | 320 | 320 | 27.08 m | 3.33 m | 2 → 245 |
| 100 m | 320 | 320 | 70.17 m | 3.45 m | 0 → 240 |
| 150 m | 320 | 320 | 110.74 m | 3.30 m | 0 → 246 |

For 150 m, the first response occurred at a median of 0.47 s, when the rolling mean still contained mostly unchanged reports. Later measurements resolved most of the initial lag. This is conditional on a sustained change and a surviving link. Under larger noise at 25 m the number within 5 m actually fell from 73 to 68 of 179 followed responses. A later mean does not eliminate measurement noise.

[Full sensitivity, timing and error table](metrics/sustained_874/summary.csv) · [Checksums](metrics/sustained_874/manifest.json)
