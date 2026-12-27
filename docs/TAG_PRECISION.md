# How accurate must the measurement timestamp be?

The [unknown quality study](TAG_ADAPT.md) tests causal methods for changing clock noise and includes a [streaming demonstration](TAG_STREAM.md).

**A variable timing error was more damaging than a constant offset.** With a simulated 50 ms position clock and surveyed camera bearings the verified 1 Hz check flagged zero of 1,200 unshifted controls. Adding a constant ±150 ms still gave zero. Raising random jitter to 200 ms flagged 114 controls. Giving just 10% of the 50 ms timestamps an extra 450 ms flagged 27. A low average delay alone is an inadequate test of the clock.

[All clock settings](metrics/pulse/tag_precision.csv) · [Repeated decisions](metrics/pulse/tag_votes.csv) · [Point estimate](ENDPOINTS.md) · [Sensor assumptions](MEASUREMENT_AIDS.md)

## Applying a single calibration

The original 2% development setting is fixed for all rows. A claim needs a directional lower limit strictly above 10 m. A supported shifted history requires all claims to fit the verified current displacement and its paired control to stay quiet. Counts within 5 m require support and use the first qualifying estimate with both endpoint splits. Each triplet includes an unshifted and two opposite shifted histories. Excess counts triplets with any excessive claim, including after an initially correct decision.

| Timestamp noise | Controls flagged / 1,200 | Excess / 1,200 | Supported / 2,400 | Within 5 m / 2,400 |
|---|---:|---:|---:|---:|
| 20 ms | 0 | 17 | 1,054 | 785 |
| 50 ms | 0 | 17 | 1,056 | 724 |
| 100 ms | 2 | 40 | 1,037 | 608 |
| 150 ms | 18 | 102 | 994 | 497 |
| 200 ms | 114 | 231 | 894 | 407 |
| 300 ms | 407 | 521 | 547 | 218 |
| 500 ms | 747 | 805 | 189 | 64 |
| 50 ms + constant offset | 0 | 23 | 1,048 | 721 |
| 50 ms + intermittent error | 27 | 91 | 1,007 | 556 |

At 200 ms the increase in control flags versus 50 ms was 9.50 percentage points (paired SE 0.74). Matching the cutoff to 200 ms on separate development draws removed all 114 flags and reduced excessive triplets to two. It also lost 206 supported shifts (8.58 points, SE 1.56). The earlier stress cutoff gave five flags, ten excessive triplets and 767 supported shifts. With 500 ms jitter even that stress cutoff flagged 419 controls.

The learned allowance supported 1,172 shifts at 50 ms with 811 estimates within 5 m. At 200 ms it supported 940 and estimated 425 within 5 m, but flagged 154 controls. Neither rule measures timestamp quality on its own.

## Can repeated observations rescue an uncertain clock?

We replayed the same cases with the fixed setting. Require the current signed limit and one or two previous limits in the same direction, taking the smallest agreed magnitude. The two-of-three option accepts the stronger of the two earlier confirmations. Link loss, a reset, a new track or an interval outside 0.25–2.25 s breaks the chain. The first estimate is computed at confirmation, with no backdating.

| 200 ms jitter | Controls flagged | Excess | Supported | Supported within six seconds | Within 5 m |
|---|---:|---:|---:|---:|---:|
| Single | 114 | 231 | 894 | 848 | 407 |
| Two consecutive | 43 | 134 | 843 | 722 | 387 |
| Two of three | 46 | 136 | 847 | 724 | 392 |
| Three consecutive | 22 | 84 | 760 | 483 | 347 |

Two consecutive confirmations reduced false flags by 5.92 points (SE 0.50). Three still left 84 triplets with excessive claims. With 50 ms jitter, requiring three lowered the count supported within six seconds from 1,026 to 526. Repeated overlapping motion fits can share the same timing error. The confirmation study is exploratory and reuses the precision panel.

## Design and replay

These are simulated timestamps for position sampling, distinct from arrival time. Each seed and clip uses the same Gaussian draw clipped at three standard deviations for all seven noise scales. One condition adds a constant offset per history, another adds a one-sided error independently to 10% of timestamps. Ignore fixes with a comparison epoch minus measurement time outside −0.75 to 2 s. The same hidden age increase, reported velocity drift, receiver outage, corrected yaw and 10–65 m persistent displacements apply across conditions. The detector never sees the true sample time.

The matched cutoff assumes known noise conditions. It uses rank 331 of 336 development triplet maxima per condition, over all release prefixes, from 24 seeds and 14 training clips. Fixed and stress cutoffs come from the earlier measurement study. Held evaluation uses 120 fresh timing seeds on ten reused synthetic clips. Paired standard errors use ten blocks of twelve seeds. Zero counts do not imply zero risk. No real feed timing or operational threshold has been established.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.tag_precision_trials "$r/Cadence836" "$d/TagPrecision" --until $until
python -m airwatch.tag_precision_results "$d/TagPrecision" "$d/tag_precision.csv"
python -m airwatch.tag_votes "$d/TagPrecision" "$d/tag_votes.csv"
python -m unittest airwatch.test_tag_precision airwatch.test_tag_votes
```

Use the local optical cache and fresh output names. The 9,072 development and 32,400 held histories each cover up to 16 simulated seconds. Completed blocks spanned 03:03:23 to 03:10:06 UTC on 27 December 2026, 6 min 43 s excluding the first block and scoring.
