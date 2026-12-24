# Can a learned camera check recover the distance when a 1 Hz report ages?

[Follow-up with repeated confirmations and an independent receiver clock](SEQUENCE.md)

**A single percentage hides a strong direction effect.** In the fresh A320neo and DA62 test, the network estimated 62 of 960 simulated ±25 m shifts within 5 m when delay increased. All 62 were behind the aircraft. When the delayed data caught up, it got **zero of 960** within 5 m. The same network produced one false response in 480 unshifted histories during an increase and two during recovery. These are synthetic results and provide no evidence of operational readiness.

![Signed distance success in the held-aircraft replication](metrics/latency936/transfer/direction.png)

At 50 m/s an unobserved half-second of extra age subtracts 25 m from apparent travel. A forward displacement of 25 m can disappear completely. A camera can support the *apparent* displacement while leaving time and distance inseparable. An independently verified [position timestamp](LATE_CLOCK.md) is still important.

## Try it

Use the [Airwatch environment](RECOGNITION.md). The [replay](../airwatch/transfer_stream.py), [synthetic examples](examples/epoch) and [network parameters](metrics/latency936/transfer/camera.json) are in the repository. Inference uses NumPy. Training uses CPU PyTorch.

```powershell
python -m airwatch.transfer_stream --demo
python -m airwatch.transfer_stream --id DEMO --events tape.jsonl
```

The second command accepts the [existing report, frame and tick format](EPOCH_RESULTS.md), including a snapshot time and either position update time or position-specific age. It consumes optical directions already extracted from frames. Use ordered arrivals with ticks advancing the decision clock. There are no network requests. The extra outputs are `transfer_response`, `transfer_estimate_m`, `transfer_interval_m` and `transfer_excludes_zero`. Read the original motion result under `change` alongside these. Legacy alerts are separate. For comparability take the first learned response per 16-second history. The online output has no ground-truth identity verification.

In the included examples neither aircraft responds to a pure hidden delay. Both miss the +25 m cancellation case. For a −25 m shift with extra delay, the first Airbus estimate is −33.22 m with interval [−57.50, −12.69] m. The Diamond gives −36.27 m with interval [−56.94, −18.25] m. The intervals show why a nonzero estimate can still be poor evidence for a particular distance. Eight local Windows CPU runs of the ten examples each took 172–206 ms per full set including tape reads, excluding imports and model loading. That measures replay throughput on precomputed bearings. The time to collect evidence is measured separately in simulated seconds.

## What changed

Training used 14 synthetic recordings of C172P, B739 and DA42 aircraft. All four A320neo and six DA62 recordings were withheld from fitting, threshold selection and interval calibration. Timing draws change between splits. Aircraft type, clip, seed, condition, true displacement, link truth and relative onset time never enter the model. The geometry, speed or pattern of missing image evidence can still suggest which recording generated the observations.

* The [1 Hz simulator](LATENCY_PLAN.md) supplies observations with correlated 3 m position errors, ±55 ms phase, 85 ms jitter, loss, duplicates and transit delay. Scenarios include an abrupt 160–640 ms age change or recovery. Every intervention shares the camera observations, arrival history, timing error, position noise and control of its paired history.
* The causal motion fit proposes a change once its absolute standardized score reaches 2.5. A network with two tanh layers of 48 and 24 units estimates directional evidence and the 10th, 50th and 90th percentiles of a residual time correction. Multiplying by speed and adding the original displacement gives distance estimates. Scores are uncalibrated logits. Training gives equal total weight to each nonempty shifted history and four times that weight to a nonempty control. The correction loss applies only to post-onset, correctly signed training proposals.
* A camera decision requires an aligned optical residual over 2 m through a continuous association. The motion-only network also has a version with this final requirement. The full network can use six image features including change, projected velocity fraction and spread. Thresholds use the maximum score per clean 16-second history, including silent histories. We choose one threshold per decision rule targeting at most 1% false responses on every calibration profile. This is an empirical target. It can fail on other aircraft.
* Credit requires a first response after onset, correct initial sign, silence on the paired clean history and, for camera rules, a retrospectively verified link. Misses and early responses remain in the denominator. `within5` uses the original motion estimate on those same responses. `adjusted5` uses the network median with a sign check. `ahead5` and `behind5` split the latter. Counts of controls repeat across magnitudes with the same timing seeds. Do not add them. Paired standard errors in percentage points group both signs and all clips by timing seed. They measure simulation noise conditional on the recordings.

## Four comparisons

**1. Remove camera features or change the training procedure.** The [first test](metrics/latency936/transfer/held.csv) uses seeds 10300–10347, fixed shifts ±25 and ±50 m and all 12 clock profiles. At ±25 m with a hidden age increase the following rules produced these first responses.

| Rule | Clean alerts / 480 | Credited sign / 960 | Within 5 m before correction | Within 5 m after correction |
|---|---:|---:|---:|---:|
| Motion fit with camera | 110 | 249 | 28 | — |
| Motion fit with camera and clock guard | 1 | 262 | 4 | — |
| Trained on motion alone | 1 | 358 | 72 | 133 |
| Same network with camera requirement | 9 | 325 | 75 | 117 |
| Full network with camera requirement | 3 | 314 | 71 | 100 |
| Continuous magnitudes with camera requirement | 3 | 298 | 60 | 80 |

Camera and motion thresholds are independently calibrated, so gating can increase observed false responses. With recovery the full network drops from 46 to 4 within 5 m after correction. Training a model to correct apparent motion can move it farther from truth.

**2. Change displacement magnitudes.** [New magnitudes](metrics/latency936/transfer/challenge.csv) use ±15, 35, 55 and 65 m. The matched 32-seed comparison trains one network on 25 and 50 m and the other on continuous uniform draws from 7–36 and 36–72 m, both signs. With hidden age at 65 m, fixed training got 17/320 within tolerance against 84/320 for continuous training. At 15 m the continuous model still got only 7/320. The public demo uses continuous training and its original threshold. The two training sets have different timing draws.

**3. Reverse which clock changes.** [Validation](metrics/latency936/transfer/validation.csv) uses fresh continuous amplitudes and shifts two seconds before, at or after clock changes. Training on ordinary, increasing and decreasing age equally, then reflecting signed displacement features, reduced recovery bias. Under simultaneous recovery, the reflected model got 173/1280 within tolerance versus 78/1280 for continuous training on all profiles. With increasing delay that ordering reversed to 117 versus 211. Reflection changes signed evidence, preserving the already sign-aligned optical component. It does not create new camera recordings.

The public model adds 6.93 m on each side of its predicted interval. Calibration uses the 90th percentile with finite-sample rank adjustment of the worst interval miss among responding arms of a paired history. Empty groups are omitted. Include controls, unverified links and early alerts, with zero displacement before onset. This differs from the first two tables, whose raw interval coverage is conditional on a credited sign. The adjusted intervals covered 557/606 first responses under increasing delay and 452/568 during recovery, with median widths 41.46 and 42.29 m. Shared controls and transfer across aircraft prevent interpreting this as a field coverage guarantee.

**4. Recalibrate and replicate.** The [fresh comparison](metrics/latency936/transfer/replication.csv) behind the figure uses new calibration seeds. At ±25 m with increasing delay, continuous correction improved 42 to 62 within 5 m, a paired gain of 2.08 ± 1.09 percentage points (one standard error). During recovery it reduced 46 to zero, a loss of 4.79 ± 0.70 points. At ±42 m, averaging the continuous and reflected logits and distance estimates helped on recovery (26 to 61 of 480) but hurt on an increase (69 to 54). Requiring agreement at the same candidate also failed to fix the ±25 m recovery problem. Keep the uncorrected estimate and do not use a learned point estimate as a replacement for independent timing.

## Reproduce the studies

The large runs need the local Cadence836 hash-checked camera cache. Use the [bank generator](LATENCY_PLAN.md#reproducing-a-batch) with a new directory and at least 532 consecutive completed seeds starting at 10000. For example, set its limit to 532 and allow enough time for the machine. Use fresh output names. The additional simulation generator resumes complete seed files in its own directory. Use a new directory after changing simulation code.

```powershell
$r = 'Results/Recognition/weather'
$b = "$r/ReplayStudy"
$o = "$r/TransferData"
python -m airwatch.transfer_data "$r/Cadence836" $o
python -m airwatch.transfer_train $b $o "$r/Transfer.json"
python -m airwatch.transfer_eval $b $o "$r/Transfer.json" "$r/TransferResults"
python -m airwatch.transfer_intervals $b $o "$r/Transfer.json" "$r/TransferAudit"
python -m airwatch.transfer_replication $b $o "$r/TransferAudit/models.json" "$r/Replication.csv"
python -m unittest airwatch.test_transfer airwatch.test_transfer_tables
```

The bank uses 10100–10147 for training, 10200–10231 for clean thresholds, 10300–10347 for testing, 10400–10447 for replication and 10500–10531 for fresh thresholds. Additional seeds are 760000–760031 for continuous training, 761000–761031 for new sizes, 763000–763023 for interval calibration, 762000–762031 for validation and 764000–764023 for 18 and 42 m replication. The mixed model pools continuous and fixed training. The final comparison followed inspection of earlier tests. It is exploratory. `python -m airwatch.transfer_plot` regenerates the chart from the public replication table using Matplotlib.
