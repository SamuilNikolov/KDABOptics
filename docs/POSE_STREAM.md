# Body attitude, height and range in one local replay

Use `--pose` with the [mixed event receiver](REPLAY_CHECK.md) and optionally combine it with [motion estimates](MOTION_STREAM.md).

```powershell
python -m airwatch.receiver --pose --motion-fit --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m airwatch.receiver --pose --id A --events docs/examples/synthetic_tracks/heavy.jsonl
python -m unittest airwatch.test_pose_stream
```

For each linked 5 Hz report, `reports[].pose` compares only the quantities available on both sides. Body heading, pitch and roll are **optional external fields** in degrees. No attitude is synthesized from horizontal speed, climb or ground track. The image analyzer must supply a corresponding field under `attitude`. Body angles never enter the selection of the optical track. Partial measurements are supported.

* A level is the median of the last five report-minus-camera differences. A change subtracts the median of the previous ten. Angle estimates use a common short arc and wrap back into [−180°, 180°). A split population can prevent a result.
* Each entry in `estimates` carries a signed value, first and last report timestamps, and counts of unique and historical links. Look at the enclosing exposure's `decision_s` for actual availability. A history-only comparison can be misattributed. Competing observations do not contribute.
* A missing field interrupts its own history. Camera center changes, missing links, new segments and excessive gaps clear all affected histories. A change of the visually estimated model resets the span-based estimates. Missing estimates do not imply agreement.
* Only a frontal-span optical scale qualifies for the range and height comparisons. Both depend on the estimated aircraft type and shape. The input height must use a common ellipsoidal reference. Pressure altitude cannot be substituted directly. These estimates are separate from the [elevation method](ELEVATION.md).
* `crossed` lists the [research thresholds](POSE_COMPARISON.md) reached by the absolute value, in the same units. Multiple overlapping windows can describe a single event. Thresholds were chosen for simulation and carry no operational significance.

## Replayed examples

Both example clips yielded 80 report records. Removing the optional `pose` field reproduced the original receiver output exactly, including the motion estimates. With the squall clip, 70 five-packet attitude windows and 60 change windows were available per angle. None crossed the lower attitude thresholds. The first 5 m height change crossing was +9.32 m for the simulated +10 m change. Three of the fifteen links relied on history alone.

The heavy-rain example supplied velocity and omitted body attitude. All attitude histories were withheld. Sixty-six height and range levels were available. The 100 m range threshold was crossed in 38 overlapping windows. On the squall clip the same threshold was crossed 24 times even though its injected change was only 25 m north and 10 m up. Absolute wingspan range remains unreliable. Use the signed samples and the support counts together.
