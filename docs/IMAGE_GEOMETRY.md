# Recovering near-head-on aircraft in a 1 Hz camera check

**A stricter check on reported motion let us use much shallower viewing angles.** On a new set of synthetic timing draws, the old 15% projection requirement missed every A320neo shift. Reducing it to 6% and requiring a larger velocity residual recovered **4,258 forward and 4,129 backward shifts in 7,200 trials per direction**. One unshifted jet history triggered a false call.

The result depends on a simulated **position measurement time** with 50 ms noise. Substituting the API time produced 10,066 false calls in 18,000 controls with this same rule. Do not apply these thresholds to a feed with undocumented timestamps. The [previous experiment](IMAGE_EPOCH.md) defines the timestamps. The [untimed approach](API_HIDDEN.md) addresses the case without a measured position epoch.

[Decisions and errors](metrics/pulse/image_geometry.csv) · [Paired comparisons](metrics/pulse/image_geometry_pairs.csv) · [Parameters](metrics/pulse/image_geometry.json)

## Local example

For a test that omits the position measurement timestamps entirely, see the [three-fix cache experiment](IMAGE_TRIPLE.md).

```powershell
python -m airwatch.image_geometry_stream --demo -70 --method g15
python -m airwatch.image_geometry_stream --demo -70 --method strict
python -m airwatch.image_geometry_stream --demo 0 --method strict
python -m airwatch.image_geometry_stream --demo -70 --method logistic --policy protected
```

The synthetic aircraft approaches at 70 m/s, passing 250 m to the side. The first replay abstains. The second estimates −70 m at 6.6 s using the 3.2 s exposure. The third sees the same lag change with no displacement and stays quiet. The fourth uses a learned decision rule. The example has exact bearings and sample times. Vary `--lag`, `--offset` and `--clock-step` in seconds, metres and seconds respectively. Without a demo or check argument the reader accepts the [same local event format](IMAGE_EPOCH.md). Missing samples stay missing. This offline experiment leaves the tower unchanged.

## Fresh timing draws on the same ten clips

Each row uses 18,000 unshifted controls and 18,000 shifted episodes per direction. Pairs of values give **forward / backward** results. A supported call must be the first call, link to the correct aircraft on both reports, exceed 10 m in the right direction with an actual shift beyond 10 m, and have a quiet matched control. Mean absolute error (MAE) includes only supported calls. Counts within 5 m use the same full denominator as support.

| Method and calibration | False controls | Supported | Within 5 m | MAE (m) |
|---|---:|---:|---:|---:|
| Original 15%, nominal | 12 | 3,309 / 3,590 | 2,080 / 2,335 | 6.52 / 6.09 |
| 10%, nominal | 40 | 6,213 / 6,629 | 3,891 / 4,190 | 5.85 / 6.04 |
| 6%, nominal | 55 | 7,863 / 7,969 | 4,767 / 4,907 | 5.86 / 5.93 |
| Strict motion, nominal | 3 | 9,124 / 9,617 | 5,731 / 6,141 | 5.08 / 5.00 |
| Adaptive motion, protected | 0 | 4,531 / 4,722 | 2,871 / 3,042 | 5.69 / 5.49 |
| Logistic, nominal | 14 | 8,635 / 9,173 | 5,202 / 5,643 | 6.64 / 6.78 |
| Logistic, protected | 1 | 7,334 / 7,795 | 4,473 / 4,879 | 6.54 / 6.69 |
| Robust distance, protected | 1 | 7,334 / 7,795 | 3,839 / 4,093 | 6.11 / 6.16 |

Strict motion supported 50.69% / 53.43% of shifted episodes. That improves on the 15% rule by **32.31 / 33.48 percentage points**, with paired standard errors of 0.36 / 0.36 points. The false-call difference was −0.05 points (SE 0.032). All three strict control calls occurred during the outage scenario. Of 9,126 / 9,620 issued calls in shifted episodes, one backward call failed the correctness check. Two additional calls per direction also fired in their controls.

The robust estimator reduced average error by 0.43 / 0.53 m (paired SE 0.19 / 0.20 m) on the same 7,334 / 7,795 protected logistic decisions. Yet 634 / 786 fewer estimates were within 5 m. The mean alone would hide that tradeoff.

### What still fails

- **Small shifts.** Strict motion supported 355 / 340 of 4,500 episodes per direction at 10–25 m. At 65–120 m the counts rose to 3,387 / 3,554.
- **Slow onset.** On the five-second ramp it supported 422 / 405 of 2,000, with MAE of 19.17 / 18.78 m. Two consecutive reports can already share part of the displacement.
- **Uncertain clocks.** At 100 ms jitter the nominal strict rule triggered in 318 controls. A 300 ms clock step caused 659. Protected logistic gave 11 and 17, and protected adaptive motion gave zero and six. With 200 ms noise even these protected rules triggered in 799 and 304 controls. All counts are out of 18,000.
- **Stamp loss.** With 25% missing plus a two-second outage, nominal strict support fell to 1,746 / 1,913. There is no API fallback. Even protected logistic produced 11,334 false calls when deliberately given the API timestamp.

## What changed

Projection is the fraction of unit velocity perpendicular to the observed bearing. Near a head-on approach a small angular error can produce a large apparent shift. The reader needs two linked reports, matched only to images already delivered at each release. The [timing study](IMAGE_EPOCH.md) describes position projection, motion integration and association. The reported shift has the sign of the reported position relative to the aircraft in the image.

All ten methods require a ray estimate and integrated velocity residual of the same sign, both beyond 10 m. Each evidence score divides the excess over 10 m by its corresponding error scale. The model assumes 50 ms jitter and 10 ms rounding throughout, even in stress tests.

- `g15`, `g12`, `g10`, `g08` and `g06` take the weaker score after enforcing the named minimum projection on both reports. The other methods use 6%.
- `strict` requires the motion score to exceed 2.5 before taking the weaker score. Its nominal threshold calibrated to zero. This makes even weak same-sign optical evidence admissible after the motion check.
- `kinematic` divides the motion score by 0.18 over the smaller projection, bounded between 1 and 2.5. `coherent` also limits the evidence by the signed change in optical displacement divided by its combined scale.
- `logistic` fits a regularized classifier on 14 sign-aligned measurements of optical and motion residuals, uncertainties, direction and speed changes. It ranks candidate pairs by the softplus of the logit. Use the score only for ranking. `robust` uses the same calls with a smooth absolute-loss regression correcting the magnitude of the velocity residual. All other methods use the earlier weighted estimate.

The fit used 41,527 candidate pairs including 30,050 verified positive examples from 40 training seeds with 50 ms, 100 ms and step errors on 14 clips. The inputs exclude actor identity, class, absolute time and true position. The learner can still exploit correlations with speed or trajectory. Labels and truth determine fitting targets and evaluation only. Calibration used 8,064 separate controls with a nominal 0.1% tail. The nominal policy uses per-episode maxima under 50 ms jitter. Protected calibration takes the worst score on each matched control across 50 and 100 ms jitter, clock step, bias, coarse rounding and loss.

The earlier 120 seeds informed the geometry choices and appear as `explore`. The `repeat` panel uses seeds 883000–883199 with the same ten synthetic test clips and nine scenarios. The noise and timing changed while the airport views stayed fixed. Standard errors group all matched observations into ten blocks of 20 repeat seeds. Paired MAE compares supported decisions at exactly the same release. Zero counts cannot bound the field false-call rate. The test detects inconsistent data and cannot attribute a cause.

## Rebuild

Start from the [image timing archives](IMAGE_EPOCH.md) including calibration and test, and use fresh paths for new outputs.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_epoch_trials "$r/Cadence836" "$d" fit --until $until
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --until $until
python -m airwatch.image_geometry "$d" "$d/image_geometry.json"
python -m airwatch.image_geometry_results "$d" "$d/image_geometry.csv" "$d/image_geometry_pairs.csv" --model "$d/image_geometry.json"
python -m airwatch.image_geometry_stream --check "$d" --method strict --model "$d/image_geometry.json"
python -m airwatch.image_geometry_stream --check "$d" --method logistic --policy protected --model "$d/image_geometry.json"
python -m unittest airwatch.test_image_geometry airwatch.test_image_epoch
```

On 27 December 2026 UTC the repeat archive ran from 06:14:49 to 06:16:16 (87 wall seconds), fitting and calibration took five seconds, and evaluation took 17. Each simulated history covers at most 16 seconds of report releases. Sequential verification on the first four repeat seeds reproduced all decisions, release times and reported distances for nominal strict and protected logistic. Across 1,080 histories each, the readers issued 0 / 175 / 197 and 0 / 152 / 147 calls (control / forward / backward). CPU p95 was 0.37 and 0.36 ms over 13,575 report calls each, under concurrent load. This excludes rendering, image detection, frame ingestion and I/O.
