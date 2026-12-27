# Review one camera track against a 1 Hz feed

The [current-payload diagnostic](ANCHOR_STREAM.md) checks each new position separately, including after a change clears or reverses.

Use the [timing screen comparison](RETURN.md#try-the-local-comparison) to inspect experimental alternatives alongside the original review.

Start here to see a position change disappear behind an older report, compare two ways of timestamping it, and check what the camera can support. These are local simulations. A discrepancy has many possible causes. This tool cannot establish GPS spoofing, jamming or aircraft identity.

## Try it in a minute

From the repository root in the [Airwatch environment](RECOGNITION.md), run the two commands below. They use bundled synthetic optical observations from two aircraft. No Unreal session, network receiver, aircraft data subscription or model download is needed.

```powershell
python -m airwatch.track_review --timing reported
python -m airwatch.track_review
```

The first run uses the API's position timestamp or age. The second uses a matching update token and an independently timestamped receipt when available. **Watch the Diamond cancellation row.** With only the reported time, the delayed position masks a real +25 m shift in the simulation. With the matching receiver it becomes visible. A minus sign means behind along travel. A dash means no estimate at that horizon.

| Diamond example | Simulated shift | Final with API timing | Final with matched receipt |
|---|---:|---:|---:|
| Clean | 0 m | — | — |
| Shift | +25 m | +25.84 m | +25.84 m |
| Hidden delay | 0 m | −18.01 m | — |
| Cancellation | +25 m | — | +25.84 m |
| Combined | −25 m | −43.01 m | −24.16 m |

These few examples illustrate mechanics. The Airbus combined case has no accepted response with the side receiver even though the simulation contains a −25 m shift. A silent result cannot clear the feed.

### Why is Lower zero on a good estimate?

In the Diamond cancellation example, the first camera-linked indication is +25.69 m at about 38.37 m/s. A change in timing of about 670 ms could account for that much apparent position change. The conservative [directional limit](DIRECTION_FLOOR.md) allows 750 ms of travel plus an uncertainty margin. Zero means the sign cannot be defended under that allowance. It does not mean the position error is zero.

For a single trace, print the initial decision, revision if available and end-of-stream health as JSON lines.

```powershell
python -m airwatch.track_review --demo diamond cancellation
python -m airwatch.track_review --demo airbus hidden --timing reported
```

## Review a local episode

Use a separate instance per target and short recording, typically 16 seconds. Supply events in delivery order on one clock. With a file use `--events episode.jsonl`. With a local pipe use `--events -`. Python callers can pass one event at a time to `Review(target, timing).push(event)` and consume the resulting iterator before the next event. `Review.run(events)` handles a whole sequence and appends the summary.

```powershell
python -m airwatch.track_review --id TARGET --events episode.jsonl
python -m airwatch.track_review --id TARGET --events episode.jsonl --timing reported
```

Use the [position event contract](POSITION_JOIN.md). Keep camera processing independent of reported positions. The input is already processed optical bearings, not video. Each event has `kind` and `arrival_s`, with seconds measured on the same clock as all other timestamps.

| Event | Required information |
|---|---|
| frame | Exposure time and a list of observations with local optical track, eye position in metres and unit bearing in the same east, north, up frame. Keep empty observations when a frame has no detections. |
| report | Snapshot time, target ID, WGS84 position, reported velocity and either position time or position age. Last contact alone is insufficient. |
| position_receipt | In keyed mode, target ID, local capture time and the opaque integer update token also attached to the report. Keep the same token for repeats. |
| tick | Advances pending work. Order after frames and reports with the same delivery time. Supply ticks through the actual end of the recording. |

A receiver token identifies one position update. It must not be derived from the location under test. Use reported mode when a matching receiver is unavailable. In keyed mode, missing tokens are errors. A recent timing match may be carried briefly through packet loss. Duplicate keys already emitted in the last six seconds are suppressed. After such a suppression the synthetic lower limit is withheld. Reported mode also omits the limit.

The first decision is immutable. A second estimate uses only accepted updates through 3.5 seconds after it and the same change point. The latest usable measurement may precede that deadline, especially after a dropout. The review does not invent time after the recording ends. Without a tick or event reaching the horizon there is no final result.

| Output | Interpretation |
|---|---|
| raw_m / adjusted_m | Signed discrepancy from the velocity-integrated track before and after the optional [camera-assisted speed correction](VELOCITY_BIAS.md). |
| signed_lower_m | Directional lower limit calibrated on synthetic keyed replay groups at the 1% target. Null when unavailable. No per-event confidence is implied. |
| apparent_clock_change_ms | Signed change in state age equivalent to the raw shift at estimated speed, under a straight constant-speed approximation. Positive means older. |
| decision_s / emitted_s | Decision time using delivered inputs and the time the caller made processing possible. |
| horizon_s / published_s | Revision deadline and actual release to the caller. Check `carried` and the age of the contributing measurement. |
| state / health | Whether any change passed and whether the latest accepted position was recent. A stale feed can coexist with a previously valid response. |

## Evidence and limits

* [Timing transfer and model comparison](DISTANCE_FIXED.md) measures which distance corrections survive a change of conditions. The alternative neural adjustment stays experimental.
* [Background gaps and outages](QUEUE_SUPPORT.md) shows why a missing receiver stream can resemble a queue. This review makes no automatic correction from other aircraft.
* [Measurement time](STATE_STAMP.md) distinguishes the time a position was measured from the time it was received. Matched receipts cannot reveal position age acquired before transmission.
* [Phone pilot](PHONE_PILOT.md) covers field capture and calibration. All methods here still need independent evaluation on synchronized real images and reports.

## Reproducibility check

We converted a complete 18-seed Forward block to local WGS84 events and replayed them through the review interface. The [aggregate audit](metrics/velocity/review_unique.csv) covers 7,020 synthetic histories across 13 profiles. The original simulator accepted 1,491 first responses. The event adapter accepted 1,500. Nine additional responses followed the extra duplicate-key check, three under an outage, two under a shared delay and four under a slower receiver. The bridge-only comparison reproduced the original decisions. The extra responses have not been credited as correct.

On common responses, first decision delays agreed within 0.1 ms. First and last available adjusted distances agreed within 1 mm. Published final limits agreed on 1,038 comparisons. The replay processed 86,157 releases in 58.74 s of laptop wall time including event preparation, loading and additional duplicate checks. This measures consistency between simulation and playback. It is not a test of real-world latency, rendering or image inference. The audit uses one repeated set of synthetic views and a previously unused block, indices 5400–5417.

```powershell
python -m unittest airwatch.test_track_review
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.track_review_audit "$r/Cadence836" "$r/Forward10" review.csv --until $until
```

The audit requires local optical recordings and completed Forward checkpoints. The bundled demonstration above runs without them.
