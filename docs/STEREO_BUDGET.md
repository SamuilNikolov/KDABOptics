# How long can a camera comparison wait?

**Processing both eyes in parallel looked feasible in a replay of recorded service times. Running them serially lost most 1 Hz comparisons.** With a 33.33 ms budget and no projection, the parallel schedule retained 2,830 of 2,908 offline comparisons. The serial schedule retained 194. Adding 8 ms of work to the parallel schedule reduced this to 1,887. This is a queue simulation, not measured performance of a live two-camera pipeline.

[Service and backlog](metrics/stereo_service.csv) · [Delivery and decision changes](metrics/stereo_budget.csv) · [Original rotation study](PROJECTIVE_REPLAY.md) · [Scheduling code](../airwatch/projective_delivery.py)

## Replay measured costs

Use the same 15 simulated recordings, three skies and five underlying aircraft passages. Take first-camera detection time and stereo grouping time from the original fixed control. Take the second camera's registration, rectification and detection time from its corresponding rotation replay. Match by recording and exact frame. Omit the 31 missing stereo exposures. Serve all other frames in order, carrying unfinished work across arrivals. A new recording starts with an empty queue.

- Parallel takes the larger eye time, then adds grouping. Serial adds all three times. The stress case adds another 8 ms to each parallel frame. It is a sensitivity test.
- The underlying measurements came from different executions. Grouping cost is a proxy. This excludes decoding, rendering, extra track replacement checks, transfer, clock synchronization and contention between devices. The simulation assumes a steady 30 Hz recording clock and no dropped work beyond the original misses.
- The parallel similarity schedule had median service 21.45 ms and 95th percentile completion age 30.23 ms including queueing. Of 7,169 images, 100 exceeded one frame and one exceeded 100 ms. The corresponding 95th percentiles were 632 ms with the extra work and 2,456 ms in serial. A modest sustained overload matters more than a few isolated delays.

## Decide at the requested epoch

Evaluate 131 state queries per recording, from 1.5 to 14.5 seconds at 10 Hz. A wait policy accepts only that epoch's completed estimate. Projection takes the newest completed estimate at or before the epoch within 100 or 200 ms, then advances it by its optical velocity. It never carries over a type label. The offline comparison has no wait limit and requires an exact epoch. No policy uses a later exposure. The 1 Hz replay independently rechecks packet support, interval endpoints and both shift directions.

| Similarity with guard | Positions / 1,965 | Projected | Histories / 3,840 | Lost / added vs offline | −25 m / +25 m | Displacement MAE |
|---|---:|---:|---:|---:|---:|---:|
| Offline | 1,601 | 0 | 2,908 | 0 / 0 | 1,562 / 2,761 | 3.89 m |
| Parallel, wait one frame | 1,578 | 0 | 2,830 | 78 / 0 | 1,541 / 2,687 | 3.78 m |
| Parallel, wait 50 ms | 1,598 | 0 | 2,898 | 10 / 0 | 1,555 / 2,753 | 3.89 m |
| Parallel, project up to 200 ms immediately | 1,599 | 1,599 | 2,913 | 25 / 30 | 1,566 / 2,754 | 3.85 m |
| Parallel, one frame then project up to 200 ms | 1,616 | 38 | 2,938 | 0 / 30 | 1,565 / 2,790 | 3.88 m |
| Extra 8 ms, one frame then project | 1,494 | 267 | 2,719 | 211 / 22 | 1,552 / 2,573 | 3.35 m |
| Serial, one frame then project | 597 | 354 | 678 | 2,251 / 21 | 367 / 642 | 2.98 m |

A lower average after losing difficult observations can be misleading. On the 657 histories common to the last row and offline, the two errors were 2.94 and 2.94 m. Counts of correct calls include only responses in the expected direction. The synthetic radio draws repeat the same histories for each schedule.

## Filling a missing estimate can hide a tracking failure

Under the parallel one-frame budget, the fallback generated 15 estimates at epochs where even the offline track had no position. **Five of the 15 were wrong by at least 20 m along the runway.** Four were in rain on the raised A320neo arrival, including a 55.86 m miss. The fifth came from the same path at sunset. In all five cases, the frame had finished processing and the tracker had explicitly failed to produce a fix. The fallback ignored that signal.

The 30 additional eligible 1 Hz histories came from other passages, 29 on the crossing and one on the DA62. They are repeated timing draws, not 30 new flights. The absence of a zero-shift directional alert in this replay does not make unconditional extrapolation safe. The next comparison should distinguish an unfinished exposure from an explicit track failure.

The [pipeline replay](STEREO_STAGES.md) compares overlapping processing with the original schedule and tests how to use a completed failure to stop extrapolation.

## Reproduction

Use the version 1 rotation archive and fixed control traces with one numerical thread. Each offline state stream is read from the parent. Recompute all 256 histories per recording and verify original support, decisions and both bounds before comparing deadlines.

```powershell
python -B -m airwatch.projective_delivery Results/rotation.sqlite Results/fixed Results/deadlines.sqlite
python -B -m airwatch.projective_budget Results/deadlines.sqlite Results/deadline-summary
python -B -m unittest airwatch.test_projective_delivery
```

Keep the local database and sidecar private. It contains 64,521 frame costs, 159,165 scheduled optical estimates and 311,040 repeated histories. Join via `schedules` on recording digest, mode and queue. Use policy plus tick for optical queries and policy plus draw for radio outcomes. To recover the contributing state, join source tick to the original optical state for the same mode. The source tick, age and completion are missing when no usable state arrived. Status separates absent exposures, delays, failed fits, unsupported and supported results. Times are in seconds, except the aggregate service table in milliseconds. Spatial errors are in metres and speed errors in metres per second. The published counts of lost and gained outcomes use the same registration's offline baseline.
