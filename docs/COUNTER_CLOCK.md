# Two measurements of elapsed sample time

**Two independent sample timers helped when one clock jumped. When they jumped together, the camera check still failed.** On 1,200 unshifted controls the rule flagged zero under a randomly timed ±0.9 s primary error and 754 when both timers jumped back 0.9 s at the age change. These are synthetic stress tests. Neither the existence nor the independence of such timers has been confirmed on an airport feed.

[539 comparisons](metrics/pulse/counter_clock.csv) · [Single clock and training](RELATIVE_CLOCK.md) · [Why the discrepancy can disappear](AGE_CANCEL.md)

## A local example

From the project root, with Airwatch dependencies installed, run the following. The command emits one first candidate or a no-candidate result. It reads local data only.

```powershell
python -m airwatch.relative_stream --demo 44
python -m airwatch.relative_stream --demo -44
python -m airwatch.relative_stream --demo 0
python -m airwatch.relative_stream --demo 0 --fault primary
python -m airwatch.relative_stream --demo 0 --fault both
```

The virtual aircraft travels at 55 m/s. At 7.2 s its extra sample age rises by 0.8 s. A simultaneous +44 m shift cancels the delay in position. The demo returned +43.80 m and −44.20 m for the signed shifts, available at 7.64 s. The next two cases stayed quiet. The last produced a false +49.30 m estimate. A silent detector can lack evidence. An alert alone cannot determine a cause.

## Paired results at 1 Hz

The challenge below uses the separate 0.9 s cancellation benchmark. Each row includes all 1,200 forward histories and the same 1,200 unshifted controls. Support means a verified, correctly signed first candidate during the displacement and no alert on that matched control. Within 5 m additionally requires accurate magnitude. A candidate is an estimated change, with no guaranteed lower limit.

| Clock condition | Rule | Control hits | Supported shifts | Also within 5 m |
|---|---|---:|---:|---:|
| Both healthy | Primary | 3 | 727 | 515 |
| Both healthy | Counter | 2 | 748 | 566 |
| Both healthy | Weighted average | 1 | 748 | 589 |
| Both healthy | Veto | 1 | 744 | 586 |
| Counter missing on 15% of samples | Veto | 1 | 531 | 414 |
| Primary jumps ±0.9 s at random | Primary | 762 | 160 | 107 |
| Primary jumps ±0.9 s at random | Counter | 2 | 748 | 566 |
| Primary jumps ±0.9 s at random | Weighted average | 15 | 702 | 479 |
| Primary jumps ±0.9 s at random | Veto | 0 | 586 | 468 |
| Two independent random jumps | Veto | 72 | 423 | 341 |
| Primary jumps at age transition | Veto | 1 | 0 | 0 |
| Shared jump at age transition | Veto | 754 | 103 | 0 |
| Both measure emission time | Veto | 815 | 0 | 0 |

With healthy timing, veto improved the within-5-m fraction over primary alone by 5.92 percentage points (paired SE 1.29). On 710 jointly supported shifts the absolute error fell by 0.85 m (SE 0.09). The healthier second counter alone did better during primary faults. Veto does not know which clock to trust. An isolated timing error exactly at the critical transition removed all supported forward shifts. Two independent jumps can still occur between the same sparse updates.

In the [10–65 m panel](FIRST_CALIBRATION.md), healthy veto gave 8,462 estimates within 5 m among 21,600 shifted histories, versus 6,940 for primary alone (gain 7.05 percentage points, SE 0.82). Control flags fell from 65 to 53 of 10,800. On the 10,834 jointly supported cases, mean absolute error improved by 0.90 m (SE 0.10). The CSV includes broader ages and changing displacements. Comparisons share ten blocks of twelve whole seeds per panel. These are replays of held synthetic scenes, with no new independent imagery.

## What the replay requires

The primary measures when the position was sampled, with 50 ms jitter and 100 ms rounding. The second observes the same sampling event, with its own arbitrary origin, up to 500 ppm clock drift, 35 ms jitter and 50 ms rounding. Both noise draws are clipped at three standard deviations. These channels differ from a second [receiver capture time](TWIN_CLOCK.md). The test uses differences only. It freezes the nominal one-increment logistic classifier and its threshold for all rules.

The default veto compares each pair of elapsed times. If either is missing or the difference exceeds 250 ms the rule skips that increment. Otherwise it uses 30% primary and 70% secondary timing. Strict and loose variants use 150 and 350 ms. Consensus requires both directions to agree and both scores to pass. The research replay leaves the original optical association unchanged. It uses only observations already released in order.

For local recordings, use `python -m airwatch.relative_stream --events events.jsonl --id DEMO`. Use the [frame, report and tick format](TAG_STREAM.md), adding `sample_counter_s` to report data. The comparison clock uses explicit `position_t`, snapshot `t` and optional `velocity_t`. A velocity timestamp more than 0.5 s from the comparison epoch breaks the check. Each sample needs a consistent integer `position_token`. Repeated tokens cannot change their values. Use one target per short episode (up to 16 s between decisions), corrected camera observations, ordered arrival times and a final tick. A positive pending count indicates undrained reports. For a single genuine sample timer choose `--method primary`. Use the [untimed replay](BLIND_FIRST.md) when only reception or pulse times exist.

## Reproduce and verify

Start with the [relative timing archives](RELATIVE_CLOCK.md) and fresh output paths.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.counter_trials "$r/Cadence836" "$d" --until $until
python -m airwatch.counter_results "$d" "$d/counter_clock.csv"
python -m airwatch.relative_stream_check "$d"
python -m unittest airwatch.test_counter_clock airwatch.test_relative_clock
```

The sequential check reproduced the first decision index and signed estimate within 0.000001 m for 649 candidates across 2,160 histories on the first held seed of all four panels, using full and incomplete counters. Across 18,775 calls, per-panel Windows CPU p95 ranged from 0.64 to 0.67 ms. This measures the linked-row check alone and excludes optical inference, association, rendering and transport.

A separate arrival-order benchmark processed 33,800 events in 1.38 s of CPU replay wall time. It repeated the five examples twenty times each (1,600 simulated seconds total). Whole-episode median was 11.94 ms and p95 was 18.39 ms including model loading, frame and report handling and optical association. The bearings were already in memory. Rendering and image recognition still need a separate performance budget.

On 27 December 2026 the second timing archive ran from 04:04:39 to 04:05:52 UTC (1 min 13 s from writer creation to last archive). Scoring finished at 04:06:54 UTC. Each replay covers at most 16 simulated seconds.
