# Can appearance checks pick a better engine pair?

On the real Bucharest sunset recording, stronger contrast at both engine centers corrected one of seven wrong localizations. It left the 17 correct Birmingham results unchanged. **The gain disappeared after requiring three-frame confirmation.** Continue treating the refinement as a measurement of visible landmark spacing, with no independent range reference.

[All candidate and timing results](metrics/rear_symmetry.csv) · [Image features](../airwatch/rear_symmetry.py) · [Replay](../airwatch/symmetry_study.py) · [Source videos and review](REAR_PAIRS.md)

## Current frame only

Every method issues a result on the same 19 scorable exposures per recording. Both engine centers must be within 10% of the reviewed separation. All successes in this table also meet the 5% criterion.

| Extra score | Birmingham correct | Bucharest correct | Bucharest fixed / damaged | Bucharest spacing MAE |
|---|---:|---:|---:|---:|
| Original winner | 17 | 12 | 0 / 0 | 21.29% |
| Mirrored brightness | 15 | 11 | 1 / 2 | 26.71% |
| Mirrored texture | 16 | 13 | 1 / 0 | 19.89% |
| Dark engine centers | 17 | 13 | 1 / 0 | 18.76% |
| Combined | 17 | 12 | 1 / 1 | 23.14% |

With [three-frame confirmation](REAR_PEAKS.md), the original Bucharest winner gave 11 correct, two wrong and six withheld. The dark-center rule gave nine correct, two wrong and eight withheld. A more selective subset can look accurate while fewer measurements are usable.

## Method and timing

Use the 12 previous grayscale candidates in every frame. Rotate and scale a local patch to align the two proposed points. Compare mirrored halves after subtracting row means to limit horizon bias, either directly or after removing a local blur. For each center, measure how much darker a small disk is than a surrounding annulus. Use the weaker of the two contrasts. Apply the fixed score bonuses in the source and then the same [ring refinement](EXIT_REFINEMENT.md) to the selected pair.

Measuring all three features for 12 candidates took 1.16 ms at the 95th percentile in Birmingham and 1.03 ms in Bucharest on one CPU worker. This excludes the original dense candidate search, subsequent ranking, refinement, decode and display. The earlier search exceeded the sunset clip frame period on many exposures.

## Reproduction

```powershell
python -B -m airwatch.symmetry_study Results/axial.sqlite Results/peaks.sqlite Results/exit-refinement.sqlite Results/bhx.webm Results/bbu.ogv Results/rear-symmetry.sqlite Results/rear_symmetry.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_rear_symmetry
```

The local v1 tables link features, costs, decisions and errors to the [original candidate archive](REAR_PEAKS.md) by source, frame and rank. Coordinates are in the 480-pixel-wide image. Reviewed errors are percentages of reference spacing. For confirmed rows, fixed and damaged refer to common issued frames. New and lost correct counts track changes in coverage. Costs and reranked counts describe the complete input sequence. Both videos are familiar case studies with a shared Birmingham template. The detector excludes the template exposure. The nine uncertain reviews remain unscored. All 829 original refinements and confirmation flags matched and an independent check reproduced all 5,803 ranking choices and 266 scored endpoint errors.
