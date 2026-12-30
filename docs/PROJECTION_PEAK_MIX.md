# Why was the warning rate higher on incomplete encounters?

**One recording contributed a mean of 28.02% of the partial encounters and 95.28% of their warnings.** At the frozen complete-encounter boundary, partial controls warned 24.60 percentage points more often than complete controls across the full sample. Comparing both groups within the same recordings and with the same weights gave a mean difference of −0.68 points.

[Plan](PROJECTION_PEAK_MIX_PLAN.md) · [440 summary rows](metrics/projection_peak_mix.csv) · [Calculation](../airwatch/projection_peak_mix.py) · [Replay](../airwatch/projection_peak_mix_study.py) · [Tests](../airwatch/test_projection_peak_mix.py)

## Compare recordings that supplied both kinds of encounter

We retained the [calibration on complete encounters](PROJECTION_PEAK.md) and shared age correction. All values below are means of the 64 repeat percentages. The same nine passages, recorded images and reference clocks were used in all repeats.

| Sample and weights | Partial warning rate | Complete warning rate | Partial minus complete |
|---|---:|---:|---:|
| All recordings, pooled in each subset | 29.45% | 4.84% | +24.60 points |
| Recordings with both subsets, weighted by partial count | 36.38% | 37.06% | −0.68 points |
| Withhold one recording, pooled in each subset | 1.99% | 4.81% | −2.81 points |
| Withhold one recording, same recording weights | 3.19% | 4.18% | −0.99 points |

A partial encounter has one or two of the three windows available. A complete encounter has all three. For each panel we retained for the within-recording comparison only recordings with both kinds of encounter. We computed the warning rate separately in each subset of each recording. We weighted both rates by the number of partial encounters in the recording. The same recordings therefore contribute in the same proportions. Giving each contributing recording equal weight instead gave a mean difference of −1.18 points.

The common set ranged from 29 to 39 of the 55 recordings. On average, it contained 230.31 of 339.72 partial encounters and 3,411.63 of 3,500.13 complete encounters. The standardized difference ranged from −3.69 to +6.12 points. Some recordings supplied very few complete controls. A large weight on a few complete histories can make both standardized rates unstable. The comparison also changes which recordings enter the calculation.

## Sensitivity to one recording

The recording with [all 188 large unshifted estimates](PROJECTION_DISPLAY_REFERENCE.md) contributed 94 of the 97 partial warnings in the original panel at the complete-encounter boundary. It supplied only two complete encounters in that panel. In some repeats it supplied none. Withholding this recording left the remaining data and all fitted thresholds unchanged. The pooled partial rate fell to a mean of 1.99%, while the complete rate changed little. We retained the recording for the primary comparison.

The large unadjusted difference does not establish that missing windows cause warnings. The two subsets differ in tracking conditions and which parts of an encounter remain observable. A rooftop study should retain an encounter ledger, including empty and partial histories. Reporting only the complete cases could hide the recording conditions associated with frequent warnings.

## Verification and reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_peak_mix
python -B -m airwatch.projection_peak_mix_study Results/peak.sqlite Results/common-weight.sqlite Results/peak-mix.sqlite Results/projection_peak_mix.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains per-recording counts linked to the matched decision archive. The public file contains both ages and four rules. Changes subtract the full sample from the sample without the recording. The share rows give the fraction of a subset contributed by the withheld recording. The number of defined repeats accompanies each summary.

A separate check identified the recording from the original distance archive, reconstructed support from report masks and applied each cutoff to the archived maxima. Rational arithmetic reproduced the standardization. The checks verified 143,000 stored count values and 3,080 public statistics. Regression tests also reproduce the marginal rates from the maximum-score study.
