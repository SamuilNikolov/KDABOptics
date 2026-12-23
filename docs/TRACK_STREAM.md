# One-camera discrepancy stream

This local adapter consumes independent optical observations and decoded positions at 5 Hz. It produces position, trajectory, velocity, height and trend results from the same sequence of camera associations. Output is incremental. The adapter needs no truth file, onset hint or access to a network. It runs after detection, visual tracking and camera calibration.

## Replay

From the project root use the research Python dependencies and the existing synthetic recordings. Use fresh paths for generated events. The command accepts standard input if `--events` is omitted.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.delivery_replay "$r/SingleOffset835" --profile prompt --seed 0 --output "$r/squall-events.jsonl"
python -m airwatch.track_stream --events "$r/squall-events.jsonl" --id S04 --hold-ms 250 > "$r/squall-checks.jsonl"

python -m airwatch.rate_example "$r/Cadence836" "$r/diamond-events.jsonl" --clip WX_Heavy_departure_DA42 --case speed10 --position radial150
python -m airwatch.track_stream --events "$r/diamond-events.jsonl" --id A --hold-ms 250 > "$r/diamond-checks.jsonl"
```

Use the [arrival event format](DELIVERY.md). Supply independent observations, consistent measurement and receiver clocks, and periodic ticks. The input position datum is WGS84 ellipsoidal height. Convert any different altitude reference independently before comparison. Missing reports and explicit invalid positions remain distinct. No frame means no new comparison or per-frame health update. A production receiver needs a separate watchdog for complete camera or event loss.

## Reading output

Each JSON line represents a released exposure. The final line may instead report pending work at end of input. `decision_s` is when the consumer could see that result. Use the enclosing frame's time for immediate results and the nested report time `t` to join all three channels. The velocity and height arrays refer to **earlier reports**. A result flushed by an epoch change carries its original epoch. A simulated end-of-input clock advance has `simulated_flush` set. An unavailable final fit can have a null decision time. Queue counters go to standard error.

| Output | Interpretation |
| --- | --- |
| `health` and `link` | Freshness of the target feed and status of its current camera association |
| `reports[].support` | Current observation is unique in the association gate, sustained by history, competing or unavailable |
| `reports[].residual` | Instantaneous right and up differences across the ray, optional span-derived metric differences, model agreement and optional pose metadata |
| `reports[].regions` | [Rolling position bounds](RAPID_SCALE.md) and two-vote persistence under each noise rule |
| `reports[].trajectory` | [Reported step](REPORT_STEPS.md) and a separate historical bearing comparison with its own gap tolerance |
| `reports[].trends` | [Rate of change](DRIFT.md) at one-second intervals over 8, 16 and 30 s where available |
| `velocity` | [Scale-sensitive velocity checks](VELOCITY_SCALE.md) after approximately half a second of later exposures. Missing velocity is explicit |
| `height` | [Conditional height intervals](ELEVATION.md) after approximately one second of later exposures and a continuous six-second report window |

The three outputs use the report ID, packet time, camera epoch and `link_sequence` for association. A new sequence starts on a new camera association or when the gap exceeds 300 ms. The velocity field `segment` is a distance model. The position mean, trend fit, velocity vote and height fit include link counts for the reports in their respective windows. Those counts describe **association history**, not independently verified identity. A prior link can survive an incorrect report which has moved far outside the initial gate. Treat any historical-only evidence as conditional on continued identity. An ambiguous observation receives no immediate optical comparison. Report-only trajectory evidence can remain available.

Within `residual`, signed values use reported minus optical. The optional `conditional` values depend on optical size and range assumptions. Signed attitude differences wrap into [−180°, 180°). These fields require simulator or other supplemental pose metadata. Ground track does not supply pitch, roll or aircraft heading. Use the named horizontal or vertical interval for its own target. The adapter exposes multiple correlated comparisons, with no fused probability or inference of spoofing or jamming.

## Example findings

In the A320neo squall replay, 36 of 80 packets had unique current support, 40 relied on history and four had no link. Both the nominal and fast position checks first responded 5.26 s into the recording, about 1.26 s after the injected shift. At the report near 10.4 s the height estimate was +9.91 m, but **all 31 supporting reports relied on history**. No velocity vectors were supplied. The adapter preserved that missing channel instead of estimating it from the disputed positions.

The DA42 replay includes a 150 m radial position error and a 10 m/s change in reported horizontal speed along travel. The prompt replay produced 30 report-versus-span velocity disagreements. One-window votes overlap. The fast transverse position check did not respond, consistent with the radial direction of the shift.

## Processing cost and delivery

The [local benchmark](metrics/track_861.jsonl) compares the trajectory, velocity and height outputs to separate CLI implementations at identical release times. The eight input and delivery combinations accounted for 484 released reports in each channel. The table gives the median duration over three timed passes after a warmup, including JSON serialization. The high percentile pools the time to produce each output line. Inputs were already decoded and camera detections were already computed. There was other CPU work on this laptop.

| Clip | Delivery | Wait | Reports | Height fits | Median time for 16 s | p99 per line |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| A320neo | Prompt | 250 ms | 80 | 39 | 177 ms | 1.91 ms |
| DA42 | Prompt | 250 ms | 80 | 39 | 198 ms | 1.99 ms |
| A320neo | Bursty | 250 ms | 71 | 0 | 144 ms | 1.55 ms |
| DA42 | Bursty | 250 ms | 71 | 0 | 167 ms | 1.56 ms |
| A320neo | Slow | 250 ms | 17 | 0 | 14 ms | 0.13 ms |
| DA42 | Slow | 250 ms | 17 | 0 | 18 ms | 0.17 ms |
| A320neo | Slow | 800 ms | 74 | 0 | 146 ms | 1.54 ms |
| DA42 | Slow | 800 ms | 74 | 0 | 169 ms | 1.60 ms |

The 250 ms slow run cost less because most reports expired. Even 74 retained reports gave no uninterrupted six-second fit. The first A320neo fast response with 800 ms holdback moved to 5.81 s. CPU timing excludes image inference, rendering, arrival delay, real-time waiting, input parsing and output I/O. It cannot establish camera-to-decision latency or Apple Silicon throughput.

```powershell
python -m airwatch.track_benchmark "$r" --repeats 3
python -m airwatch.check_track
python -m unittest airwatch.test_track_stream
```
