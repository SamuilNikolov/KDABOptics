# Telling observation gaps apart

An unexplained change in reported position is different from a loss of position fixes. A receiver may also stop delivering the aircraft's reports entirely. Looking only at the last camera frame cannot distinguish these cases when the camera also stops.

Use this local diagnostic on a copy of the same [mixed events](DELIVERY.md) as the [single-track replay](REPLAY_CHECK.md). Its clock is driven by independent receiver ticks. It needs neither a visual match nor an active report stream. It never fills gaps with new positions.

```sh
python -m airwatch.source_health --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m unittest airwatch.test_source_health
```

The default output records state changes. Add `--all-ticks` for every receiver tick. The `decision_s` timestamp is when that state became visible. The latest released measurement time and the arrival time of the latest raw input are kept separate. A late packet is traffic but cannot refresh a stale measurement. A second aircraft's reports cannot refresh the selected ID.

| Report state | Meaning |
|---|---|
| awaiting | The startup observation window is still open |
| available | The latest timely target packet contains a position |
| no_fix | A timely target packet explicitly set `position_valid` to false |
| conflict | Conflicting values arrived for the same target and timestamp within the buffer |
| traffic_without_fresh_data | Target packets arrived recently but a current measurement has not been released |
| silent | No fresh release and no recent traffic from this target |

Camera states use the same startup, traffic and silence distinction. A timely frame is either `empty` or contains `observations`. The latter can be a different aircraft. Neither state establishes identity, camera calibration, report accuracy or the source of an outage.

A measurement remains current until its timestamp plus the reorder buffer and the applicable gap limit. Defaults are 250 ms of buffering, 750 ms for the nominal 5 Hz report stream and 250 ms for the 30 Hz camera. Use `--hold-ms`, `--report-gap-ms` and `--camera-gap-ms` for other design assumptions. The consumer publishes at the next real tick, so tick spacing also bounds how quickly it can change state. An input with no ticks produces no output. A completely stopped producer needs separate process supervision. The program never advances the clock to simulate pending decisions at end of input.

In the bundled squall replay, the first report and empty frame are released 0.26 s after the start. Optical observations appear at 0.51 s. All 474 camera frames and 80 reports are delivered. The example's final timer ticks intentionally continue beyond the recording. They show camera silence at 16.46 s and report silence at 16.81 s. Those two events mark the end of available data. No interference was introduced.

This monitor tracks releases with bounded storage even when hundreds of reports arrive without imagery. It is a separate diagnostic. A stalled camera can still exhaust the unified comparator's pending queue on a long uninterrupted feed. Restart the comparator with a new evidence interval after a prolonged outage.
