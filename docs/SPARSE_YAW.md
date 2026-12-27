# Pointing correction when seven in ten matches are missing

The [buffered camera study](YAW_BUFFER.md) tests longer retention and processing time while keeping the 1 Hz report deadlines unchanged.

**Pooling delivered reference readings over a short window helped.** In a second simulation with independent timing draws the per-frame median flagged 361 of 1,200 unshifted histories. Requiring agreement across several landmarks and times and falling back to the original view reduced this to **44**. That is a 26.42 percentage point reduction (paired SE 1.22) versus the per-frame median and 6.92 points (SE 0.94) versus leaving yaw uncorrected. The stable camera still gave only two flags.

**Blanking frames without agreement cost most of the useful detections.** It reduced 44 control flags to 13 but supported only 85 of 2,400 shifts, down from 422. Every history had at least one usable fix. Counting histories alone would miss the loss of continuity.

[Full results](metrics/pulse/sparse_yaw.csv) · [Original dense and sparse study](LANDMARKS.md)

## What changed at 1 Hz

These counts use the frozen [joint diagnostic](ANCHOR.md), 2% group calibration and limits strictly above 10 m. The last column counts individual eligible optical projections across all three arms. Groups include the control and both directions of displacement, so a group can be affected even if its control stayed quiet.

| Reference policy | Controls flagged / 1,200 | Groups with excess / 1,200 | Supported shifts / 2,400 | Within 6 s | Usable fixes |
|---|---:|---:|---:|---:|---:|
| Stable camera | 2 | 5 | 376 | 259 | 40,066 |
| Uncorrected yaw | 127 | 187 | 464 | 391 | 39,901 |
| Per-frame median | 361 | 396 | 428 | 299 | 39,904 |
| Pooled median | 65 | 74 | 400 | 288 | 40,023 |
| Consensus with fallback | 44 | 53 | 422 | 306 | 40,040 |
| Consensus with blanking | 13 | 15 | 85 | 61 | 32,418 |
| Blanking and delayed delivery | 27 | 33 | 129 | 104 | 31,539 |
| Blanking and reference outage | 3 | 4 | 45 | 23 | 30,513 |
| Blanking and corruption burst | 29 | 31 | 82 | 62 | 31,095 |

Consensus with fallback had 1.75 percentage points fewer control flags than pooling alone (SE 0.88). Its support differed from the per-frame median by −0.25 points (SE 0.69). Bias can sometimes help the true shift cross the threshold. Do not rank these policies by the support column alone. With the separately [retrained rule](OPTICAL_FAULTS.md), consensus with fallback gave 12 control flags and supported 61 shifts, compared with four flags and 142 supported shifts without compensation.

## Design

Use the [same synthetic reference assumptions](LANDMARKS.md#what-was-observable), with 70% independent loss, two contaminated directions per update and a ±0.25° yaw step concurrent with a hidden state age increase. Match identities are assumed. No static feature detector is evaluated. Use only reference estimates delivered by the exposure time. The simulation preserves downstream camera delivery times and corrects rays before association.

* The per-frame median needs three measurements. The pooled version needs three across at most six updates in the preceding 550 ms including the current update. Both expire after 600 ms and fall back to the original view.
* Consensus takes the median of readings within 0.075° of the pooled median. Require five such readings, at least 60% of all available readings, three distinct sites, two timestamps and at least one inlier in the last two updates. A valid estimate lasts 250 ms from delivery. Either fall back to the original view or deliver an empty frame after expiry and during startup.
* The last three conditions separately stress blanking with 500 ms delivery instead of 30 ms, a one-second loss of all references centered on the change, or six corrupted directions instead of two for 800 ms starting at the change.

Each condition has 120 fresh seeds across the same ten clips. The controls and both shifts share timing, noise, occlusion and image data. Shift size is uniform from 10 to 65 m. Onset is within ±3 s of the age increase. The support and excess definitions follow [the first study](LANDMARKS.md#scoring). Paired standard errors use ten blocks of twelve seeds. Reuse of footage limits transfer. The 32,400 histories run for up to 16 simulated seconds each. The first and last completed blocks were 02:27:16 and 02:31:33 UTC on 27 December 2026, 4 min 17 s apart, excluding initial block generation and analysis.

## Reproduce

Use the local optical cache and fresh output names.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.sparse_yaw_trials "$r/Cadence836" "$d/SparseYaw" --until $until
python -m airwatch.sparse_yaw_results "$d/SparseYaw" "$d/sparse_yaw.csv"
python -m unittest airwatch.test_sparse_yaw
```
