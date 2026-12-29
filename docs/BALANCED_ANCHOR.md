# How much of the position gain depends on the sample mix?

**The 4 m cap still reduced error when each simulated aircraft counted equally.** The size of that improvement depended on which aircraft were present. For Guarded, removing one seed at a time left a reduction of 0.26 to 1.02 m. Full correction was more sensitive to the sample mix. These are five omissions of the same data. The range is descriptive.

[96 matched estimates](metrics/balanced_anchor.csv) · [Optical correction](BOUNDED_ANCHOR.md) · [Analysis code](../airwatch/balanced_anchor.py)

## Matched Guarded histories

| Unit given equal weight | Original MAE (m) | Full correction (m) | Cap at 4 m (m) | Change with cap (m) | Range after dropping one aircraft seed (m) |
|---|---:|---:|---:|---:|---:|
| Report history | 3.34 | 2.68 | 2.58 | −0.76 | −0.95 to −0.33 |
| Recording | 3.42 | 2.74 | 2.63 | −0.78 | −0.98 to −0.30 |
| Passage | 3.66 | 3.00 | 2.80 | −0.85 | −1.10 to −0.23 |
| Aircraft seed | 3.56 | 2.93 | 2.75 | −0.81 | −1.02 to −0.26 |

Every row uses the same 7,812 common histories of 14,080 scheduled. Only 35 of 55 recordings contributed. Each recording has 256 repeated timing and report realizations. There are nine simulated passages from five aircraft seeds. Report noise and camera timing draws can repeat across conditions. The analysis never treats these rows as independent flights.

The capped correction improved the aircraft-weighted backward 25 m call rate from 46.7% to 67.4%. Forward success dropped from 91.0% to 75.5%. A smaller absolute error alone is insufficient to choose a live setting.

## Comparing detectors on the same observations

Silhouette supplied 3,842 common histories from 17 recordings. For a fair conditional comparison between detectors, restrict both to the **3,729** histories supported by all twelve arms on the same recorded images and report draws. That leaves 17 recordings, nine passages and five seeds. The remaining 10,351 scheduled slots had at least one missing arm. With equal seed weights, Guarded displacement MAE was 3.46 m originally, 2.89 m with full correction and 2.71 m with the cap. Silhouette yielded 4.89, 3.19 and 3.32 m respectively.

Dropping a single seed could make full correction worse than the Guarded original by 0.07 m on this common set. The cap improved every single-omission comparison by at least 0.18 m after rounding. Omission reweights fixed predictions. All training folds and previously chosen constants stay frozen. These are sensitivity checks on a small synthetic set, without confidence intervals or independent external validation.

## Reuse the analysis

```powershell
python -B -m airwatch.balanced_anchor Results/bounded.sqlite Results/balanced.sqlite Results/balanced_anchor.csv
python -B -m airwatch.check_balanced_anchor
python -B -m unittest airwatch.test_balanced_anchor
```

Begin with the [bounded study](BOUNDED_ANCHOR.md#reproduction-and-joins). The version 1 store keeps the complete parent metadata and digest. Join the two detector recordings by image source digest, seed, start, sky, configuration, cohort and aircraft, then pair the draw index. The `recordings` table retains both original IDs. The `membership` table stores all 14,080 eligibility masks. `scores` preserves each cell's support and means, with nulls for unsupported cells. `mass` records the share given to each retained recording for the full sample and every omitted seed. Divide share by eligible draws in that recording to obtain per-draw weights.

- `within` requires all six corrections for the specified detector. `across` requires all twelve detector and correction pairs.
- For each recording average only matched draws. Weight by count for pooled draws, or give each supported recording equal weight. For equal passages, first average recordings sharing seed and start time. For equal seeds, also average passages within each seed. Recompute all weights after each omission.
- All direction columns are fractions. The ±15 m columns measure inside-threshold calls in the injected direction. The ±25 and ±40 m columns measure correct direction. The threshold remains 20 m. Bias uses aligned report minus optical estimate, in metres. Negative MAE changes favor the correction relative to the same detector's original on the same rows.
- A separate reaggregation of the per-recording means reproduced all 96 changes and both omission endpoints to within 0.00000001 m. The public validator checks every pooled within-detector row against the preceding table.
