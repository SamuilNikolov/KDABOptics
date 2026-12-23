# Ongoing 1 Hz latency study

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
python -m airwatch.latency_run "$r/Cadence836" "$r/ReplayStudy" --until $until --limit 8
```
