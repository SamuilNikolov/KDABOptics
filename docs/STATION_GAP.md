# Can a busy receiver expose a common delay?

The [projection follow-up](STATION_REPAIR.md) tests correcting the position using the gap duration, including cases where that correction creates false discrepancies.

A half-second delay looks like one missing emission on a nominal 2 Hz stream. If many independent streams pass through a common queue before timestamping, a new delay can briefly interrupt the entire flow. We test whether that interruption can tell a camera detector when to use its conservative screen.

[Paired results](metrics/pulse/station.csv) · [Development cutoffs](metrics/pulse/station.json) · [Single-stream comparison](PHASE.md)

## Held results

**With a simultaneous 500 ms delay on every stream, 12 background clocks reduced responses on unshifted histories from 486 to 1.** The detector still estimated only 219 of 2,400 shifts within 5 m with a verified first response, correct sign and a quiet matched control. Detecting a disruption and measuring a displacement are different tasks.

Each cell gives strict hits out of 2,400 shifts followed by responses on 1,200 unshifted controls. The single-stream column is the phase reset rule. The other columns switch to the same conservative optical screen using the background gap alone.

| Timing | Single stream | 4 background | 12 background | 32 background |
|---|---:|---:|---:|---:|
| Shared queue | 234 / 66 | 253 / 106 | 283 / 2 | 258 / 1 |
| Renewal and queue | 199 / 289 | 258 / 102 | 274 / 2 | 262 / 2 |
| Full-cycle delay | 84 / 486 | 150 / 196 | 219 / 1 | 218 / 1 |

At 12 background streams, the full-cycle improvement was 5.63 percentage points in strict hits (paired SE 0.73) and −40.42 points in control responses (SE 0.83). Under renewal with a queue these changes were +3.13 (SE 0.49) and −23.92 (SE 1.22). Under regular emission with a queue they were +2.04 (SE 0.53) and −5.33 (SE 0.53). Without a queue, ordinary timing produced 745 versus 750 strict hits and zero control responses with either rule. For the full-cycle delay, switching to the learned blend gave 311 hits with 27 control responses.

**The common path is crucial.** With 12 background streams, unshifted responses rose to 121 with staggered delay, 266 when only half the streams shared the queue and 278 when only the target was delayed. Older state before emission produced 319. When only background traffic was interrupted, strict hits on an otherwise ordinary target dropped from 750 to 485, whether the interruption came from delay or a blackout. Both are evidence against automatic correction from silence alone. The camera and timing study took about 8 min 26 s. Computing the additional background scores used two short passes totaling about 15 s of wall time.

## What the monitor can observe

Measure the longest gap among non-target receipts delivered so far, restricted to 15 seconds of capture history. Include silence up to the decision time. Start at the first receipt and require at least 20 observations spanning at least three seconds of exposure. Multiply gap duration by the observed rate, computed from the number of intervals divided by exposure. The statistic excludes position, identity, target receipts, change time and camera information. The separate camera detector still needs a linked track to respond. No inference about which aircraft share a receiver can be made from imagery here.

Calibrate a separate threshold for each stream count at the 98th percentile across 2,016 development histories under ordinary, renewal, wander and increased-loss conditions. Use the largest score across all possible response times per history, including histories with no opportunity. The primary rule substitutes the physical scan when this score exceeds threshold. The other variants require both screens to indicate timing problems, accept either screen or use the learned optical blend. No rule shifts the reported aircraft position.

## Conditions and limitations

These additional streams are simulated timing sources only. They need no accompanying images and do not imply the presence of that many visible aircraft at KDAB. Each has independent initial phase, equal probability of periodic or renewal timing, independent loss (15% or 40%) and separate receiver delivery jitter. Use nested subsets of 4, 12 and 32 sources. The assumption of a sudden shared delay increase is favorable to a gap detector. Test a 50% shared path and change times spread over ±300 ms as violations. Other controls include a reception blackout without a target delay, a change confined to background traffic, a delay confined to the target and older state before emission.

Reuse the [same camera prefix study](PHASE.md), with equal paired denominators and ten timing blocks. These comparisons reuse outcomes across stream counts and context variants. They are not independent replications. The simulation aligns clocks by replaying the environment draws. It reconstructs each decision from the stored relative time and subtracts 10 microseconds before checking availability to cover float32 rounding. No future receipts enter a decision. The primary comparison is 12 background streams against the single-stream reset detector on periodic, renewal and full-cycle queues and ordinary clocks.

## Reproduce

Finish the Phase checkpoints first. Use fresh outputs and the published phase calibration. Station generation can resume if it reaches an unfinished source checkpoint.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.station_trials "$r/Phase" "$r/Station" --until $until
python -m airwatch.station_results "$r/Phase" "$r/Station" "$r/station.json"
python -m airwatch.station_results "$r/Phase" "$r/Station" "$r/station.json" --evaluate "$r/station.csv"
python -m unittest airwatch.test_station
```
