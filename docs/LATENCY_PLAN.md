# Ongoing 1 Hz latency study

[Try the independent timestamp and camera replay](WITNESS.md)

[Compare learned distance estimates on held-out aircraft](TRANSFER.md) including a local 1 Hz demo and direction-specific results when a feed catches up.

This follows [the receiver experiment](EPOCH_RESULTS.md). A discontinuity in the reported clock can produce the same change in apparent position as a physical displacement. Camera agreement can support the movement inferred from a report while leaving its cause unresolved. The first question is how often a decision survives that ambiguity on a paired clean replay.

## Repeated simulated histories

Use the original 24 KDAB camera tracks with independent draws of timing, measurement error, onset, cache age, loss and delivery. Run exactly one position opportunity per second. A completed seed contains 1,440 outcomes, comprising 24 clips × 12 profiles × zero change and ±25 and ±50 m along travel. Do not count these as independent flights. Keep these recordings separate from analytical or additional cameras.

Each clip receives one unknown onset between 5 and 8.5 s, a shared clock phase in ±55 ms, 85 ms signed jitter with 0.15 adjacent correlation, a cache change of 160 to 640 ms, and the [prior network settings](EPOCH_PLAN.md). Independent packet loss is 15%. Original angular observations and report clocks are identical for the comparison arms. The 12 conditions cover ordinary position-age metadata, omitted age, gradual changes, recovery from a stale cache, asynchronous velocity, coarse ages, velocity bias, doubled noise, half-reported age, a separate timing reference, random age and two seconds of silence. The timing reference is a sensitivity test with rounded 20 ms age and 15% additional missing matches. It requires an external time observation. It cannot be inferred by polling the stale source.

The worker stores only prospective hypotheses above an absolute standardized score of 2.5. Every scheduled case is kept even if empty. Observation labels, onset, aircraft, scenario and true shift are for scoring or splitting only. Prospective model inputs are the 22 numerical features in `airwatch/latency_bank.py`. A positive distance means farther along travel. Earlier than onset, wrong signs, wrong links and matched clean responses disqualify a credited detection. Evaluate raw false indications separately. Compare motion, linked image, ambiguity screens and changes in signed optical residual. These rules do not identify spoofing or jamming.

## Reproducing a batch

Use the [Airwatch environment](RECOGNITION.md) and the local Cadence836 camera cache. The worker creates a new study manifest and saves each complete seed atomically. Restarting the same design with the same deadline skips completed seeds. Choose a new folder for a new study. The worker checks its UTC deadline between clips, reserves 3 GiB of disk space and caps its own batch storage at 1,500 MiB. A file named `STOP` in the output folder stops the worker after its current clip.

```powershell
$r = 'Results/Recognition/weather'
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString('o')
python -m airwatch.latency_run "$r/Cadence836" "$r/ReplayStudy" --until $until --limit 24
python -m airwatch.latency_study "$r/ReplayStudy" "$r/Pilot" --counts 10 6 8 --units 48
```

## First comparison

An image can corroborate an apparent jump even when a hidden delay caused it. In the omitted-age condition the camera rule responded on 42 of 192 clean histories. A 600 ms clock guard reduced that to one, yet only 3 of 384 shifted histories yielded an estimate within 5 m. The distance still includes the unobserved age change. Use these results to distinguish a reliable sign from a reliable distance.

| Omitted age, ±25 m | False / 192 | Right sign / 384 | Within 5 m / 384 |
|---|---:|---:|---:|
| Velocity bias comparison | 56 | 161 | 23 |
| With linked camera support | 42 | 117 | 9 |
| Camera support and clock guard | 1 | 121 | 3 |
| Camera residual change | 41 | 111 | 8 |
| Linear ridge score | 1 | 17 | 3 |
| Nonlinear motion score | 0 | 34 | 4 |
| Nonlinear score with camera features | 0 | 49 | 5 |
| Same score requiring explicit image support | 0 | 40 | 2 |

[Full first-response table by profile and direction](metrics/latency936/pilot.csv). Each row for the same method and profile reuses the same controls. Count those controls once. The learned scores use weighted least squares with a ridge penalty. The nonlinear variants add 48 fixed random tanh features. Scores predict the presence of a correctly directed change and are not probabilities. Only explicit image decisions require a verified identity. A missing optical observation can itself affect a learned score. Distance is the original motion estimate for every method.

Train on seeds 10000–10009, set a common threshold per model on clean maxima in 10010–10015 targeting at most 1% per calibration profile, then test on 10016–10023. No threshold is chosen from test outcomes. Training and evaluation reuse the same 24 simulated clips and the same change magnitudes. This measures sensitivity to new timing histories only. Zero observed errors here cannot establish a low field error rate. Where a delay and a displacement cancel, even the detected direction can become unreliable. Independent timing evidence is the next comparison.
