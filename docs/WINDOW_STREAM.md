# Comparing directions around a packet timestamp

The [clock-window check](CLOCK_WINDOW.md) can now consume local camera and report events as they arrive. It emits **conditional lower bounds in metres** for one requested feed ID. It examines every direction in the camera. It never assigns the ID to an image or uses the reported speed, model or attitude.

```sh
python -m airwatch.window_stream --events docs/examples/synthetic_tracks/squall.jsonl --id S04 --tolerance-m 12
python -m airwatch.window_stream --events docs/examples/synthetic_tracks/heavy.jsonl --id A
python -m unittest airwatch.test_window_stream
```

Omit `--events` to read standard input. Use [the same arrival events](REPLAY_CHECK.md) as the other replay tools, with measurement times and arrival times on a common clock. Use ticks during idle periods. A frame includes an observations array, possibly empty, with unit `ray_enu` and fixed `eye_enu` in the KDAB tangent system. Start a new frame `epoch` on a calibration change. Use WGS84 longitude and latitude in degrees and ellipsoid height in metres. Resolve vertical datums before use. Unresolved barometric altitude cannot be substituted directly.

## Timing and invalid data

* For a report at time t, the receiver waits for the first exposure at or after t + 250 ms. With the default 250 ms reordering buffer the decision is at least 500 ms after t, plus sampling and any extra delivery delay. Single is also held to this point for convenience. The offline Single benchmark uses its actual earlier exposure time.
* Each accepted target packet gets one row. `decision_s` records release time. `simulated_flush` identifies a simulated clock advance at end of input. Reports that never receive a closing exposure have no decision time. The arrival queue counts rejections separately on standard error.
* Camera changes, missing positions, absent directions and gaps over 65 ms from window end to closing exposure interrupt a streak. A method without enough observations has a null bound. Three positive packets with successive spacings of 100–300 ms are required for `conditional_discrepancy`. Consecutive positive outputs share data. A zero lower bound is inconclusive.
* The motion limit is 90 m/s, angular tolerance 0.12°, time allowance ±250 ms and position allowance 12, 18 (default) or 24 m. These are experimental assumptions. There is no online test here to establish target presence, noise compliance or the cause of disagreement. Never treat the four methods as independent confirmations.
* The receiver bounds the frame history to half a second, rejects more than 256 exposures in that window and permits at most 512 outstanding target packets. An idle camera requires upstream health monitoring.

## Two examples

Both shipped [synthetic inputs](examples/synthetic_tracks) released 80 reports. In each, 78 received evaluations, one had no direction and one reached end of input before the window closed. With 18 m, all four comparisons stayed silent in both examples. With 12 m, Nearest gave 38 positive **decision packets** in the squall and Trim two gave two. Nearest first responded at 4.96 s of receiver time, about 0.96 s after the simulated 25 m north, 10 m up step. Its lower bound then was 5.32 m. Single and Trim five stayed silent. All four stayed silent on the DA42 radial displacement. The smaller allowance is illustrative. These two clips cannot justify selecting it or establish that the positions met the allowance.

## Timing check

Run `python -m airwatch.check_window_stream` to verify response counts and release times, including the first lower bound on each positive series. The timing loop uses one warm-up and ten checked repeats on parsed events in memory. With numerical libraries limited to one thread, this Windows laptop measured the following at the 18 m setting while a separate local study was running.

| Synthetic clip | Median CPU replay wall time for 16 s | Longest of ten | Median decision lag | 95th percentile lag |
|---|---:|---:|---:|---:|
| Squall | 47.50 ms | 50.19 ms | 510 ms | 540 ms |
| Heavy rain | 58.06 ms | 59.62 ms | 516 ms | 536 ms |

The first two times cover all four comparisons, ordering and position conversion. They exclude capture, rendering, image inference, parsing and output. Lag uses the receiver timeline and excludes simulated flushes. The largest delay here comes from waiting for the later exposure and buffering arrivals. Neither measurement establishes end-to-end camera throughput.
