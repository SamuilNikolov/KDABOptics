# How stable is the alarm threshold?

**Retraining still recovered more precise backward displacements in all 2,000 resamples. The false-alarm difference was less stable.** On the large clock step, retraining yielded 237 more precise backward results than changing only the threshold. The central 95% of resampled differences ran from 186 to 284. The corresponding difference in false calls ranged from −4 to +13.

[Analysis plan](IMAGE_STABILITY_PLAN.md) · [Bootstrap results](metrics/pulse/image_stability.csv) · [Original comparison](IMAGE_BROAD.md)

## What changed between repetitions

The eight allowed false controls make a small number of extreme cases important. We resampled 64 calibration timing seeds with replacement. Each draw kept all its camera views, flight histories and clock conditions together. All methods used the same draws. Each cutoff came from the ninth-largest per-history maximum on that resample. Ties at the threshold never triggered.

Weights, test examples, trajectory estimates and optical links stayed fixed. We recomputed the first qualifying pair for each distinct threshold. Changing a cutoff can select a different measurement. Counting only how many previous alerts survive would miss that effect.

## Results on the same 10,800 evaluation histories per arm

Each cell shows the original count and the 2.5th–97.5th percentiles across calibration resamples. Precise means supported within 5 m in the correct direction with a quiet matched control. The large step is 0.95–1.65 s and the outside step is 1.70–2.40 s.

| Rule | Large step, precise backward | Large step, false | Any false in 12 scenarios | Outside step, false |
|---|---:|---:|---:|---:|
| Original direction, recalibrated | 32 (23–45) | 4 (1–10) | 4 (1–10) | 12 (6–20) |
| Original distance, recalibrated | 25 (25–60) | 2 (2–6) | 2 (2–7) | 2 (1–2) |
| Fixed margin | 31 (22–110) | 1 (1–2) | 21 (14–43) | 4 (1–457) |
| Retrained direction | 269 (226–309) | 9 (4–15) | 13 (7–19) | 71 (43–103) |
| Retrained distance | 101 (64–135) | 4 (1–8) | 4 (1–8) | 7 (1–12) |

**The fixed margin was particularly sensitive outside its intended range.** The original four false calls became as many as 1,550 under a resampled cutoff. For the direction comparison, retraining increased false calls across the twelve conditions in 1,870 of 2,000 resamples. The paired difference was nine with a percentile range of −1 to +17. Precise forward results improved by 57 with a range of 13 to 124.

Only 21–24 distinct cutoffs occurred per method. Repeating a rare example in a draw can move the threshold substantially. These ranges describe sensitivity to this calibration sample. They exclude new camera sites, retraining variability, unseen fault families and actual field error rates. A rooftop collection should reserve separate days for calibration and evaluation and retain every quiet observation window.

## Reproduce locally

```powershell
$d = "Results/Recognition/weather/Forward10"
$until = [DateTimeOffset]::UtcNow.AddMinutes(10).ToString("o")
python -m airwatch.image_stability "$d" "$d/image_stability.csv" --until $until
python -m unittest airwatch.test_image_stability
```

The calculation first reproduces the stored thresholds and the original counts from the [extended clock panel](IMAGE_BROAD.md). It uses local calibration and evaluation archives, checks for a stop request and writes only aggregate output. The seed is 899000. The analysis ran 08:22:06–08:22:13 UTC on 27 December 2026. It replayed existing synthetic observations. It did not collect additional flight time.
