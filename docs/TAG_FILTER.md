# Should the camera comparison smooth the sample clock?

**At 200 ms jitter, a filter that allows an abrupt change in age supported 397 of 2,400 simulated shifts, up from 274.** The same frozen adaptive detector flagged zero of 1,200 controls in either case. The gain was 5.13 percentage points (paired SE 0.38). The number measured within 5 m rose from 109 to 176, up 2.79 points (SE 0.91). The same filter made accurate timestamps worse and lagged during the first two seconds of a real age change.

[All detector comparisons](metrics/pulse/tag_filter.csv) · [Timestamp errors by phase](metrics/pulse/tag_filter_timing.csv) · [Original calibration](TAG_ADAPT.md)

## Holding the adaptive detector fixed

Use the common calibration unchanged across all three noise levels and all three filters. Each row counts 2,400 shifted histories and 1,200 paired controls. Excess counts triplets with at least one excessive claim in any arm.

| Jitter | Age filter | Supported | Within 5 m | Controls flagged | Excess |
|---|---|---:|---:|---:|---:|
| 50 ms | Direct | 668 | 467 | 0 | 0 |
| 50 ms | Exponential | 396 | 132 | 0 | 2 |
| 50 ms | Mixture | 635 | 426 | 0 | 0 |
| 200 ms | Direct | 274 | 109 | 0 | 1 |
| 200 ms | Exponential | 334 | 103 | 0 | 1 |
| 200 ms | Mixture | 397 | 176 | 0 | 0 |
| 500 ms | Direct | 46 | 5 | 1 | 1 |
| 500 ms | Exponential | 180 | 35 | 1 | 5 |
| 500 ms | Mixture | 186 | 35 | 3 | 11 |

At 50 ms, the mixture reduced the within-5 m rate by 1.71 points (SE 0.54). At 500 ms, the mixture improved support by 5.83 points (SE 0.64), but just 35 of 2,400 shifts were quantified within 5 m. Affected triplets increased by 0.83 points (SE 0.22). These outcomes argue against unconditional smoothing.

The result also depends on the downstream allowance. With a uniform multiplier calibrated separately for each filter and noise level, the mixture at 200 ms supported 776 versus 705 direct. Three controls were flagged versus two. With a joint calibration of the optical agreement rule, the same comparison gave 479 versus 486 supported and zero control flags in both. Using the original fixed 50 ms cutoff on a 50 ms clock, exponential smoothing alone turned zero flagged controls into 154.

## Timing before the optical check

Each method used the same releases at a given jitter level. Time error is the difference between the inferred and simulated sampling epochs. The transition window is the first two seconds of source pulses after the hidden change to an older position. The reference time is used for evaluation only.

| Simulated jitter | Releases | Direct MAE | Exponential MAE | Mixture MAE | Direct → mixture during the transition |
|---|---:|---:|---:|---:|---:|
| 50 ms | 13,755 | 39.42 ms | 108.67 ms | 49.99 ms | 38.29 → 69.98 ms |
| 200 ms | 13,746 | 157.48 ms | 155.85 ms | 131.80 ms | 152.42 → 215.98 ms |
| 500 ms | 13,197 | 369.69 ms | 274.26 ms | 273.06 ms | 355.81 → 415.89 ms |

At 200 ms the mixture reduced mean absolute error by 25.69 ms (paired SE 0.89 ms) overall but increased it by 63.56 ms (SE 3.46 ms) during the transition. Timing error matters most where we need to distinguish an apparent position jump from a real shift. Intervals outside −0.75 to 2 seconds are dropped before smoothing. This selection and clipping the simulated noise draws at three standard deviations affect the observed error distribution.

## Methods and evaluation

Each method observes comparison time minus the attached position sample timestamp in release order. Direct applies the measured age. Exponential retains 55% of the previous filtered age. The mixture uses at most twelve observed ages. It gives equal prior mass to no change or one unknown change, distributes the latter across possible boundaries and averages the three assumed noise scales. A latent age level has mean 0.70 s and standard deviation 0.55 s. Within-level fluctuations have standard deviation 0.12 s. The model returns a posterior mean for the latest age. Filters reset after gaps over 3.25 s. Only the timestamp changes before velocity projection and camera linkage.

The [measurement study](MEASUREMENT_AIDS.md) supplies the shared hidden age increase, position noise, independent velocity drift, camera correction and receiver outage. Persistent positive and negative 10–65 m shifts and their controls share each timing draw. Each method uses the same tapes with matched random noise. Support requires a quiet paired control, at least one signed lower limit strictly above 10 m in magnitude and no such limit exceeding the verified current displacement in its direction. Within 5 m requires support and uses the point estimate at the first crossing. The quantity `seen` counts histories with at least one eligible opportunity for the specified method.

The `fixed` setting keeps the earlier 50 ms allowance. The `common` setting keeps the [unknown-quality study](TAG_ADAPT.md) calibration. For `joint`, each filter and method gets one cutoff across all three jitter conditions, and `matched` assumes known noise quality. Both new cutoffs use the 2% setting on all prefixes of 336 development triplets per condition. There are 24 development seeds on 14 training clips and 120 fresh test seeds on ten reused synthetic clips. Paired standard errors use ten blocks of twelve whole test seeds. No real timestamp capability is assumed. The local streaming diagnostic still uses the original timestamp.

## Replay

Use new output paths and the local optical cache.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.tag_filter_trials "$r/Cadence836" "$d/TagFilter" --until $until
python -m airwatch.tag_filter_timing "$r/Cadence836" "$d/TagFilter" "$d/tag_filter_timing.csv" --until $until
python -m airwatch.tag_filter_results "$d/TagFilter" "$d/tag_filter.csv"
python -m unittest airwatch.test_tag_filter
```

The 9,072 development and 32,400 held histories each cover up to 16 simulated seconds. Completed blocks spanned 03:20:28 to 03:25:55 UTC on 27 December 2026, 5 min 27 s excluding the first block and scoring.
