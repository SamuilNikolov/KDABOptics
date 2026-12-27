# Which timestamp would reduce along-track error?

The [one- and two-boundary comparison](SPLIT_SCAN.md) uses the same timing conditions without any extra measurement timestamp.

**The time a receiver saw a message and the time the position was measured are different quantities.** In a simulation we can vary the precision of a hypothetical timestamp attached to the actual position. This establishes what additional timing information might buy. It does not establish that a real provider supplies it, that the timestamp is trustworthy or that it is synchronized to the camera.

A useful field checklist is to record original position-specific times, local receipt times and frame exposure times separately. Document each clock, precision, time base, reset behavior and any extrapolation or caching upstream. Do not convert receiver or snapshot time into measurement time simply by changing a field name.

## Intervention

Before association and camera corroboration, transport the reported position to the existing comparison epoch with

```text
projected point = reported point + reported velocity × (comparison epoch − measured position time)
```

Both times must use the same clock. The comparison epoch comes from the existing keyed receiver or its carry policy. Use signed differences, leave velocity and arrival order unchanged and never look ahead. This linear approximation does not correct angular acceleration, velocity error or incorrect tags. The downstream detector still models 90 ms jitter in every arm, so this is a test of input correction in an unchanged system. If the clock is not available the normal input is unchanged.

* **Raw** uses the point as supplied. **Pulse** supplies the exact simulated transmission time. **Ideal** supplies the exact simulated measurement time. The last two are diagnostic references.
* **ms20, ms50, ms100, ms200** add zero-centered timing noise using common standard normal draws clipped to ±3, multiplied by the indicated milliseconds. **Smooth** applies a causal lag filter to ms100. Use 55% weight on the latest observation and reset when lag changes by more than 300 ms.
* **Constant** adds a common ±150 ms bias to ms50. **Jump** adds a ±300 ms change to ms50 at the nominal switch, including in the baseline case. The sign is random by seed and clip. This is a deliberate stress case.
* **Missing** drops 30% of ms50 tags plus a 2.5 s window and falls back to the unprojected point. **Hold** uses the same mask and a filtered lag for up to 2.25 s after the last available tag. Blending corrected and uncorrected measurements can itself create an apparent shift.

## Matched design

Use 24 timing seeds on 14 development clips, then 120 independent timing seeds on ten separate synthetic clips. The clips are reused across arms and in other studies. The first 16 s of each replay are available. The API supplies nominal 1 Hz snapshots of a nominal 2 Hz source with variable delays, missed updates, duplicates and a keyed side receiver. The API schedule uses the regular pulse case without a shared queue change. Measurement tags, when present, arrive with the positions. All variants share the same snapshots, times, camera frames and random draws.

The underlying position starts with 250 ms nominal age plus a common offset within ±80 ms and correlated jitter with 90 ms standard deviation. Clip this base age to 1–600 ms. Spatial noise has 3 m standard deviation per axis with temporal correlation. Velocity noise has 0.45 m/s standard deviation per axis.

| Condition | State timing and disturbance |
|---|---|
| Baseline | Base age only |
| Onset | Both position and velocity get 100–750 ms older |
| Recovery | Both start older and recover |
| Drift | Onset plus a signed speed error ramping to 0.75–3.25 m/s over two seconds |
| Position only | Onset affects only position |
| Outage | Onset plus a 2.5 s side receiver outage |
| High jitter | Onset with 162 ms timing jitter before clipping |

The age change occurs 4.5–9.5 s into the clip. On each history inject zero, positive and negative shifts along the velocity tangent at its noiseless state epoch. Use 15, 25, 40 or 60 m two seconds before, at or two seconds after the nominal switch. A shifted state is displaced even when the clock stamp is exact. The experiment never sends a message to an external receiver.

## Scoring

The primary comparison is **ms50 versus raw on age onset at the first response**. Include both the strict signed distance score and the control response count. A strict hit requires a first response after onset with a verified optical track, correct initial and current signs, distance error at most 5 m and no response on the corresponding unshifted control. An input correction can change association and which responses qualify. Compare absolute errors on the common subset as well as reporting each method's conditional error.

The later horizon takes the latest available estimate up to 3.5 s after the first response. The column `first_by6` requires the first response within six seconds. A later refinement may become available after that deadline. Each row compares against raw for the same case, size and horizon. Standard errors keep all clips and paired arms together in ten complete 12-seed blocks on test. The two development blocks are exploratory. A low response count on unshifted histories alone is insufficient evidence of good detection.

## Local reproduction

Per-event observations stay local. Use a fresh folder with the original optical cache and an explicit deadline within ten hours. Restart with the same inputs to resume verified checkpoints.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.state_stamp_trials "$r/Cadence836" "$r/Stamp" --until $until
python -m airwatch.state_stamp_results "$r/Stamp" "$r/stamp.csv" --split test
python -m unittest airwatch.test_state_stamp
```

The [mixed error study](JOINT_FAULTS.md) uses a different base age distribution. Compare paired methods within each study.
