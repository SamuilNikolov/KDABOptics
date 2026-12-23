# Comparing a reported shift with a moving visual track

The optional `--motion-fit` argument adds the [Persistent estimate](MOTION_FIT_RESULTS.md) to the [receiver](../airwatch/receiver.py). Use decoded positions at 5 Hz and timestamped camera directions. No network connection or Unreal session is required.

```powershell
python -m airwatch.receiver --motion-fit --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m airwatch.receiver --motion-fit --id A --events docs/examples/synthetic_tracks/heavy.jsonl
python -m unittest airwatch.test_motion_stream airwatch.test_motion_noise airwatch.test_motion_fit_report
```

Each JSON line describes a receiver event. Inside `reports`, keep the original `gate` record for the decision, the original measurement and the source. The flag implies `--gate cautious14_raw18`. A different policy is rejected. No motion field appears when the gate stays silent. A sustained level reports `level_unchanged` and keeps its rolling average. Only an accepted jump or block can receive a revised vector.

* For `motion_fit.status == "estimated"`, `right_up_m` is the estimated **report minus visual change** in local camera right and up axes, in metres. The fit uses the estimated split and 18 contiguous measurements through the current exposure. Read the containing event's `decision_s` for delivery time. The fitted split often predates that event.
* A missing link, changed track, changed camera origin, new segment or time gap invalidates the old history. The readout checks the original split and vector, then withholds the new vector if its inputs fail. It requires increasing exposure times no more than 65 ms after each report. `unsupported_exposure`, `different_history`, `insufficient_history` and `invalid_geometry` carry no substitute vector.
* `jitter_weight` is the fitted relative weight of models that allow extra along-motion noise. It has no calibrated interpretation as the probability of a clock error or of deliberate interference. A link supported by history alone remains provisional. The vector does not recover depth or independent altitude.

## Local CLI checks

Both example replays produced 80 position records. After removing the optional motion fields, all events exactly matched the same gate with this option disabled. The squall clip produced five estimates. Its first estimated step had historical support only. Linked measured **24.89 m right, 10.37 m up**. Persistent measured **24.97 m right, 10.39 m up**. The synthetic input was a 25 m north and 10 m up report displacement. Earth and camera axes differ. The heavy clip produced no estimate under this association and gate. Silence cannot establish that the position was correct.

On this Windows laptop, after one warmup, ten in-memory squall replays with single-threaded numerical libraries took 246 ms median and 251 ms at the 95th percentile per 16 seconds of input. The 50 calls producing a motion estimate took 2.69 ms median, 2.90 ms at the 95th percentile and 3.49 ms maximum for the additional readout. Wall times used a monotonic clock around receiver iteration and around `Readout.push`. These timings exclude JSON parsing and serialization, rendering, image detection and the configured 250 ms hold. They measure computation on stored observations only.
