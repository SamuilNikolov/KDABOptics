# Recognition and position across five skies

**Guarded recovered more positions and correctly identified more aircraft at scheduled times.** In the fully crossed KDAB testbed it returned 438 positions at 660 checks. Silhouette returned 226. Guarded correctly labeled 271 of 298 supported type calls, Silhouette 95 of 114. All 27 Guarded label errors occurred in backlight or sunset at the primary sample times.

[Weather and configuration counts](metrics/weather_grid_scores.csv) · [Weather transitions](metrics/weather_grid_contrasts.csv) · [Model transitions](metrics/weather_model_pairs.csv) · [Sensitivity to individual passages](metrics/passage_sensitivity.csv)

## What happened under each sky

One recording per combination of 11 camera configurations and five weather recipes gave **55 paired recordings**. Both models received identical inputs in each pair. The primary optical schedule has 12 checks per recording at whole seconds 3–14. Only a label issued alongside a supported position receives credit. Two other Guarded votes lacked a usable position. The [acquisition protocol](WEATHER_LAYOUT.md) gives the camera, motion, zoom and weather checks.

| Recipe | Silhouette positions / 132 | Guarded positions / 132 | Guarded correct / issued | Guarded correct +40 m / 2,816 |
|---|---:|---:|---:|---:|
| Clear noon | 100 | 99 | 85 / 85 | 1,796 |
| Cold front with rain | 0 | 85 | 68 / 68 | 1,582 |
| Backlight | 9 | 68 | 26 / 46 | 1,131 |
| Three cloud layers | 116 | 114 | 80 / 80 | 1,937 |
| Near sunset | 1 | 72 | 12 / 19 | 1,366 |

**Rain still cost coverage.** Relative to noon, Guarded lost 27 positions, gained 13, supported both conditions 72 times and missed both 20 times. On the 72 common estimates, along-runway mean absolute error was 3.70 m at noon and 2.99 m in rain. This does not show that rain improves localization. Only seven of nine passages contributed to the intersection. For the sunset comparison, five contributed and all five had higher error at sunset.

**The hardest recognition failures were systematic.** In backlight, 15 of 20 wrong Guarded labels swapped DA42 and DA62. Four Cessna samples and one Boeing sample also became Diamonds. All seven sunset errors came from one B739 crossing. Three became A320neo and four DA62. These are repeated observations of few aircraft. Perfect label precision among the 68 calls in rain still leaves 64 scheduled checks without a correct label. Scoring all 10 Hz ticks would change these counts.

The [per-eye analysis](VIEW_VOTES.md) shows how the two views contributed to Diamond errors and measures the cost of requiring both classifiers to agree.

## 1 Hz position discrepancies

Use the same pre-associated [paired timing comparison](PERSISTENT_GAP.md) on 256 matched timing histories per recording. The inputs include simulated packet losses, camera error bounded at 20 ms and a position-age reading bounded at 50 ms. The schedule, image capture and processing cost are separate. These results assume the optical solution can be used at its intended epoch without a delivery deadline.

| Outcome | Silhouette | Guarded |
|---|---:|---:|
| Usable histories / 14,080 | 3,842 | 7,812 |
| Correct direction for +40 m | 3,842 | 7,812 |
| Correct direction for −40 m | 3,708 | 7,750 |
| False direction at zero | 0 | 0 |
| Unresolved at zero | 134 | 62 |

At +40 m, **3,729** histories succeeded with both models, **4,083** only with Guarded and **113** only with Silhouette. Both missed 6,155. The difference here came from usable optical observations. The direction test worked on every usable +40 m history under the assumed timing bounds. The negative displacement was harder. Missing comparisons, especially in backlight, remain a larger issue than direction classification under these specific assumptions. Unknown camera timing can reverse that conclusion. See [clock faults](ABSOLUTE_CLOCK.md) and the [deadline experiment](QUEUE_DEADLINES.md).

## How much does one passage change the comparison?

The 11 configurations use **nine simulated passages**. The arrival and departure each appear again with a higher second camera. Group those views together. Aggregate matched cells within each passage, then average the nine passage estimates equally. Repeat after removing each entire passage in turn. The bounds below are the smallest and largest resulting differences. These ranges measure sensitivity to individual passages. They provide no confidence level. These deterministic passages do not constitute a representative random sample of flights.

| Measure | Silhouette | Guarded | Guarded minus Silhouette | Range after one omission |
|---|---:|---:|---:|---:|
| Supported position | 36.11% | 74.44% | +38.33 pp | +35.63 to +43.33 pp |
| Correct label, all scheduled times | 16.02% | 44.17% | +28.15 pp | +25.21 to +30.21 pp |
| Correct +40 m direction | 29.32% | 62.94% | +33.62 pp | +31.06 to +38.03 pp |
| Correct −40 m direction | 28.19% | 62.40% | +34.22 pp | +31.73 to +38.67 pp |
| Along-runway MAE | 5.50 m | 3.93 m | −1.56 m | −1.79 to −1.08 m |
| Vertical MAE | 0.33 m | 0.41 m | +0.08 m | +0.07 to +0.09 m |
| Forward speed MAE | 1.94 m/s | 1.84 m/s | −0.10 m/s | −0.21 to +0.07 m/s |

Here pp means percentage points. Each error uses only the **218** epochs where both models had a supported estimate. Weighting those epochs equally gives along-runway MAE of 6.00 m and 4.24 m. Equal passage weighting yields the table above. The position and correct-label coverage advantage survived every omission. The vertical error increase also survived. The speed difference changed sign, so this study does not establish a stable speed benefit.

For Guarded alone, the change in correct-label coverage from noon to backlight ranged from −50.52 to −35.94 percentage points across omissions. For sunset it ranged from −61.98 to −49.48. For rain the range crossed zero. Noon and rain came from the same acquisition cohort within every configuration. Every noon-to-sunset comparison crosses cohorts. The latter differences may include changes between recording sessions. Each recipe also changes multiple visual properties together. All measurements are synthetic. The [separate real approach](FIELD_SCALE.md) has no independently calibrated flight trajectory.

## Reproduction

The first three commands below need only Python's standard library and the checked-in aggregates. The final two use the private [weather database](WEATHER_LAYOUT.md#matched-comparison-protocol) and project dependencies to regenerate model transitions and test the collector.

```powershell
python -B -m airwatch.check_weather_grid
python -B -m airwatch.passage_sensitivity
python -B -m airwatch.passage_sensitivity --output Results/PassageStudy
python -B -m airwatch.passage_pairs Results/grid.sqlite Results/weather_model_pairs.csv
python -B -m unittest airwatch.test_sky_crossover airwatch.test_passage_sensitivity
```

[Model pairing](../airwatch/passage_pairs.py) matches by configuration, sky, source digest, perturbation digest and time or draw. No integer take ID alone is used across cohorts. The [checker](../airwatch/check_weather_grid.py) reconciles both acquisition and configuration subtotals, type-balanced rates, transition margins and error means. The [passage calculation](../airwatch/passage_sensitivity.py) uses the aggregate counts and common-support means at five decimal places. The local versioned omissions table records the digest of the four source tables, contributions, missing support and the estimate after each omission. Empty error fields indicate absent evidence. A single contributing passage cannot supply an omission range. Totals, subgroups, draws and alternative methods must not be added together as extra flights.
