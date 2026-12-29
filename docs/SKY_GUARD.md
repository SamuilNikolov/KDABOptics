# When should the optical model ignore the sky preset?

**Requiring two criteria to agree kept the worst false-warning count at nine across eight additional color changes.** Nearest RGB alone reached 86. Much of the difference came from falling back to the pooled calibration. The combined rule used the pooled model in 105 of 120 recording–color combinations. With 100 ms of extra unreported age, the mixture had fewer false warnings and more forward detections than the combined rule on average.

[All 182 comparisons](metrics/sky_guard.csv) · [Selection rules](../airwatch/sky_guard.py) · [Replay](../airwatch/sky_guard_study.py) · [First-frame lighting](SKY_CHOICE.md)

## Eight additional color stresses

All methods use the same 15 simulated recordings from five moving passages. The table gives ranges of false warnings and averages of correctly signed responses per color change over 3,676 usable four-report windows. The five earlier settings are separate controls in the CSV. The underlying flights and packet histories are repeated across colors and rules.

| Selection | False, shared delay | +25 m | −25 m | False, extra 100 ms | +25 m | −25 m |
|---|---:|---:|---:|---:|---:|---:|
| Pooled | 9 | 3,065 | 3,274 | 32 | 1,966 | 3,549 |
| Nearest RGB | 4–86 | 3,120 | 3,231 | 7–120 | 2,082 | 3,540 |
| Normalized RGB | 4–86 | 3,151 | 3,222 | 7–118 | 2,129 | 3,527 |
| Agreement | 4–86 | 3,102 | 3,269 | 7–122 | 2,022 | 3,557 |
| Unique plausible class | 4–73 | 3,100 | 3,266 | 29–41 | 2,025 | 3,554 |
| Both criteria | 4–9 | 3,076 | 3,274 | 29–32 | 1,983 | 3,555 |
| Mixture | 6–25 | 3,178 | 3,200 | 9–18 | 2,140 | 3,526 |

With original image colors, the combined rule selected 11 correct sky presets and pooled four moving recordings. Mean 3D error was 2.61 m versus 2.92 m pooled. False warnings fell from nine to four with the shared delay. On the eight new settings, just one of the 15 unpooled choices was incorrect. Mean 3D error across the eight settings rose to 2.87 m. The mixture averaged 2.77 m. A favorable average error does not establish a better alarm rule. The extra timing delay is hidden during prediction, so selecting the method by that delay would leak the evaluation scenario.

## Method

* Use the same other-seed templates and first camera descriptors as the [color study](SKY_CHOICE.md). The agreement rule requires nearest RGB and nearest normalized-color centroid to choose the same preset.
* For the second criterion, consider unknown log brightness within ±0.20 and a red/blue log gain of equal and opposite sign within ±0.11. Subtract the bounded common and red/blue components of each log RGB difference. Measure its remaining Euclidean length. For each sky, set the radius to the largest distance of one training seed from the mean of the other three, with a 0.01 floor. Accept only a unique compatible preset.
* The combined rule uses a specific calibration only if both checks yield the same preset. All other cases use the pooled fit. These checks use the same image and can fail together. The mixture is the previous weighted average of per-observation corrections.
* Apply the eight additional changes to the original RGB descriptors alone. Cross brightness multipliers 0.86 and 1.12 with red/blue log gains ±0.08. Also multiply green by 1.06 or 0.94 alone, or in combination with brightness 0.91 and respective log gain +0.07 or −0.07. Clip channels to [0,1]. Reuse the full detector measurements and simulated packet schedules. This isolates selection errors. The test does not represent re-rendered or independently acquired footage.

The guard design was motivated by the earlier color failures. No thresholds were fitted to the evaluation flights. No production setting changed.

## Reproduce

```powershell
python -B -m unittest airwatch.test_sky_guard
python -B -m airwatch.sky_guard_study Results/sky-choice.sqlite Results/sky-transfer.sqlite Results/anchor-depth.sqlite Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/rotating-anchor.sqlite Results/cue-direction.sqlite Results/vectors.sqlite Results/sky-guard.sqlite Results/sky_guard.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The v1 archive stores 715 color inputs, template distances and mixture weights, five sets of training radii and 195 blended motion sequences with status codes. Use the parameters view for all 1,365 moving choices. Resolve discrete actions against the [transfer archive](SKY_TRANSFER.md) by moving id, preset and robust model. Use the blends table for mixtures. Pool and wrong-class counts for mixtures are undefined. The earlier 75 mixture controls reproduce exactly. A separate audit checked every eligibility count, combined choice, pooled and wrong assignment totals, 3D errors, coverage and signed calls across all 182 aggregate rows.
