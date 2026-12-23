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

## One process for health and comparison

For prolonged camera outages, use the combined consumer. The original unified comparator queues up to 512 target reports while waiting for imagery. This adapter retires unusable reports without waiting for a future frame.

```sh
python -m airwatch.receiver --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m airwatch.receiver --id A --events docs/examples/synthetic_tracks/heavy.jsonl
python -m unittest airwatch.test_receiver airwatch.test_source_health
```

Use one synchronized time base, 5 Hz target reports, camera exposures and independent ticks. The input can also come from stdin. Each output line has a `kind` field.

* `exposure` carries the original unified comparison fields. Keep `session`, camera epoch, target ID and report time together when joining delayed outputs.
* `source_health` gives the status changes described above, even if no frame arrives.
* `session_end` releases pending velocity and height fits as unavailable and marks unfinished follow-ups. A gap of 250 ms between exposures or an explicit camera epoch change ends the session. A new session requires a fresh association. A frame with no detections is still an exposure.
* `unobserved` gives a no-exposure result for each released report that cannot be matched during camera downtime. Once the camera is inactive the adapter waits until the 65 ms matching period has passed, including the input hold time. End of input also releases unmatched reports.
* `closed` gives counts of released and still-buffered inputs. Send a final real tick after outstanding deadlines before ending a complete replay. The receiver never invents future data or advances time on shutdown.

During a test outage with 800 consecutive reports without imagery, each packet received one explicit unavailable result in all three channels. The next frame started a separate session. On the two bundled examples, every ordinary exposure matched the existing comparison, with 474 and 480 frames and 80 reports each. Three in-memory runs with JSON serialization took median 546 ms and 669 ms for the respective 16 s replays on the Windows laptop during another computation. This excludes parsing, sensor acquisition, recognition, transport and output I/O. The numbers measure processing cost only.

## Brief loss of a bearing

The receiver now adds an optional `gap_check` to a position report on the third linked report after a short optical interruption. The camera must keep releasing exposures throughout the interruption. The [rules and measurement assumptions](OCCLUSION.md) require six linked reports before the gap, one or two missing bearings, three linked reports after it and no loss of the underlying association. The record includes both onset brackets, the report and optical changes, association support and four experimental policy votes. A fit is emitted even if every vote is false. Its absence is not evidence of agreement. The continuous track decisions remain separate.

A missing observation can break a rolling measurement window even while the association survives. `link_sequence` identifies that uninterrupted window. `changes.link_epoch` and `gap_check.association_epoch` identify the retained link within a camera session. Comparing these two identifiers as if they were interchangeable previously stopped the unified consumer once it filled a new window after a brief interruption. The two rolling estimators now share the window identifier. A camera timeout, new session, competition, invalid position or missed packet cannot supply a bridge.

As a local regression check, masking the S04 [squall example](REPLAY_CHECK.md) from 3.8 to 4.2 s produced a single fit at the 4.60 s packet. The optical jump was +24.43 m right and +10.31 m up, with all three returning observations depending on the retained link. The artificial mask and known injected timing make this a demonstration only. Both unmasked CLI examples retained all existing position, height and velocity outputs.

```sh
python -m unittest airwatch.test_receiver_gap airwatch.test_receiver airwatch.test_unified_stream
```
