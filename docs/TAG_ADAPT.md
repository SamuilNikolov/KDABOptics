# What if the clock quality is unknown?

The [sample clock smoothing study](TAG_FILTER.md) changes timestamp processing before optical association and measures errors during a sudden age change.

**Requiring optical and motion agreement helped more than using one conservative allowance for every report.** On fresh synthetic 1 Hz timing histories the agreement rule supported 3,744 of 21,600 shifts, versus 735 under a single multiplier on the original uncertainty. Both used the same calibration challenge. The paired gain was 13.93 percentage points (SE 0.43). The agreement rule affected 23 of 1,200 groups with at least one excessive lower limit, versus five for the conservative rule.

**A separate position sampling timestamp is still required.** We withheld its quality, including when it degraded. The result does not apply to a feed that only supplies arrival time. See the [untimed baseline](UNTIMED.md), [clock precision study](TAG_PRECISION.md), [frozen models](metrics/pulse/tag_adapt.json), [paired measurements](metrics/pulse/tag_adapt_group.csv) and [local streaming demonstration](TAG_STREAM.md).

## Fresh transfer across changing clocks

Every group shares one timing seed and optical clip across nine conditions. Each condition contains an unshifted control and two opposite persistent shifts of 10–65 m. The first two columns below count all 21,600 shifted histories. The last two count groups out of 1,200, once per group even if several clocks fail. These group counts are deliberately stricter than the per-condition control rates.

| Calibration and method | Supported | Within 5 m | Groups with a control flag | Groups with any excess |
|---|---:|---:|---:|---:|
| Earlier fixed 50 ms | 7,341 | 3,752 | 801 | 899 |
| Earlier stress | 7,099 | 3,121 | 432 | 509 |
| Common, uniform multiplier | 735 | 158 | 5 | 5 |
| Common, trimmed increments | 2,767 | 1,390 | 5 | 7 |
| Common, two-level scatter | 3,335 | 1,701 | 10 | 16 |
| Common, optical agreement | 3,744 | 1,895 | 10 | 23 |
| Common, quantile regression | 2,579 | 1,168 | 3 | 4 |
| Common, adaptive regression | 3,582 | 1,829 | 8 | 24 |
| Limited, adaptive regression | 5,578 | 2,732 | 57 | 125 |

Support requires at least one signed lower limit strictly above 10 m in magnitude, a quiet paired control in that condition and every qualifying claim to fit the current verified displacement. The [endpoint estimate](ENDPOINTS.md) is scored at the first such decision. Within 5 m additionally requires support. An excessive claim at any point counts against its group. The group target of 2% is a calibration setting. Finite tests at or below the target do not establish reliability.

## The cost of suppressing false alarms

Each condition now counts 1,200 controls and 2,400 shifted histories. Compare the original fixed rule to the common adaptive regression.

| Measurement clock | Control flags before → after | Supported before → after | Within 5 m after |
|---|---:|---:|---:|
| 50 ms jitter | 0 → 0 | 1,118 → 741 | 523 |
| 200 ms jitter | 106 → 0 | 963 → 278 | 117 |
| 500 ms jitter | 734 → 2 | 211 → 56 | 10 |
| 50 to 300 ms | 227 → 2 | 829 → 408 | 209 |
| 300 to 50 ms | 176 → 0 | 856 → 299 | 145 |
| 500 ms burst | 265 → 3 | 712 → 388 | 188 |
| ±300 ms clock step | 67 → 0 | 927 → 578 | 206 |
| Random walk | 139 → 0 | 782 → 434 | 172 |
| Previous sample timestamp | 139 → 1 | 943 → 400 | 259 |

At 200 ms, control flags fell 8.83 points (paired SE 0.60) while support fell 28.54 points (SE 0.78). With the 500 ms burst, flags fell 21.83 points (SE 1.59) and support fell 13.50 points (SE 1.18). At 500 ms sustained noise, all common methods quantified fewer than 1% of shifts within 5 m. Abstention explains much of the apparent improvement in false alarms.

## How the estimates work

Use at most twelve contiguous linked fixes through the current release. Project positions to their comparison epochs with the attached sample times before linkage. Integrate reported velocity, project the motion residual on travel and fit two constant levels by least squares with at least two observations on either side. The scatter remaining after that split estimates local motion uncertainty. It can include timing, position or velocity error.

* Uniform uses the verified step and its original uncertainty. Trim adds the RMS of increments after removing the largest absolute increment and dividing by √2.
* Split combines the fitted two-level uncertainty with 60% of the original uncertainty in quadrature. Guard requires the projected ray, fitted level change and verified step to agree in direction. It uses the smallest of their magnitudes.
* Quantile and adaptive estimate an allowance from a ridge-smoothed 90th percentile regression using the original and split scales respectively. The 59 inputs include optical consistency, scatter around the change, velocity variation and sensitivity to the newest observation. No simulator identity, absolute time, injected amplitude, clock profile or future release enters inference.

The models use 36 fresh fitting seeds on 14 training clips. The common cutoff uses rank 331 of 336 group maxima from the earlier precision development split, across all prefixes, directions, controls and nine noise profiles. Limited calibration excludes 300 and 500 ms Gaussian jitter from that maximum. Regression fitting still includes them. Both cutoffs were frozen before scoring the fresh panel.

The previous panel repeats the [precision study](TAG_PRECISION.md). The fresh panel uses seeds 847008–847127 and the same ten held synthetic clips, including an independent 2.5 s receiver outage, reporting bias drift, a hidden age change and simulated optical reference correction. All shifted histories use the same onset within three seconds of the age change across conditions. The 500 ms burst lasts three seconds. Clock steps, random walk and timestamp carry use 50 ms base jitter. The walk accumulates independent 100 ms Gaussian increments per source sample. Carry substitutes the preceding source timestamp on 15% of draws. Paired errors use ten blocks of twelve whole seeds. The six changing-clock profiles are absent from the fitting set. Reusing images limits transfer claims.

## Reproduction

Use the completed precision archive and local optical cache with new output paths.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.tag_transfer_trials "$r/Cadence836" "$d/TagTransfer" --until $until
python -m airwatch.tag_adapt_results "$d" "$d/tag_adapt_group.csv" --train --model "$d/tag_adapt.json"
python -m unittest airwatch.test_tag_adapt airwatch.test_tag_stream
```

The 13,608 fitting and 32,400 fresh test histories span up to 16 simulated seconds each. Completed blocks spanned 03:12:55 to 03:18:59 UTC on 27 December 2026, 6 min 4 s excluding the first block and scoring.
