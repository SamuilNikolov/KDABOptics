# Replaying the velocity consistency check

Use the [local stream format](REPLAY_CHECK.md) at 5 Hz. Supply timestamps on a single clock, a report ID, WGS84 longitude, latitude, ellipsoid height and velocity in KDAB ENU coordinates. Alternatively provide true ground track, speed and vertical speed as described in the [velocity comparison](TRANSVERSE_VELOCITY.md). Body heading cannot substitute for ground track.

```sh
python -m airwatch.closure_stream --id A --events docs/examples/synthetic_tracks/heavy.jsonl
python -m airwatch.closure_stream --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m unittest airwatch.test_closure_stream
```

Omit `--events` for standard input. Output includes one line per released target packet. Frames are optional. The receiver uses the usual 250 ms arrival buffer. Supply ticks to advance the clock during idle periods. Incomplete, conflicting or late packets can interrupt a measurement series. An end-of-file advance beyond the most recent event has `simulated_flush` set. Reorder and rejection counts go to standard error.

The estimators and units are defined in [Motion closure](MOTION_CLOSURE.md). Read `enu_mps` as the integrated velocity minus the motion implied by positions, expressed as a rate. A positive vertical component means that the reported climb exceeds that implied by height evolution. A mismatch can also come from a position step, vertical datum change, latency, missing data or discretization. A constant position offset is invisible to this comparison once the entire window is shifted. Do not interpret the result as an optical speed measurement.

## What the receiver actually emitted

In the synthetic DA42 heavy-rain replay, the feed shifts 150 m along the line of sight after seven seconds. It also changes horizontal speed by 10 m/s along the direction of travel. The four-second endpoint rule gave the following on 80 packets. The first 20 accumulated history.

| Window relative to change | Decisions | At least 4 m/s | Median magnitude |
|---|---:|---:|---:|
| Entirely before | 15 | 0 | 1.71 m/s |
| Across the onset | 20 | 20 | 43.99 m/s |
| Entirely after | 25 | 25 | 9.94 m/s |

The seven-second endpoint rule gave ten windows entirely after onset. Their median was 10.00 m/s. The high value across onset reflects the abrupt position change. Even the later estimates can contain the derivative of a changing radial offset. Agreement of the median with the injected speed in this example does not identify which telemetry channel is wrong.

On this same replay the four-second [optical check](REPLAY_CHECK.md) had 22 comparable post-onset intervals with both distance scales. Median transverse magnitudes were 1.03 m/s using reported distance and 2.49 m/s using apparent wingspan. The two checks answer different questions. The squall input lacked a usable reported velocity on all 80 packets and the receiver explicitly withheld measurements. The windows overlap heavily and the examples are development fixtures.
