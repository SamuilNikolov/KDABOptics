# Setting the control target on encounter maxima

**A boundary fitted to complete encounters reduced their mean unshifted warning rate from 8.25% to 4.84%. At the same boundary, 29.45% of partial encounters warned.** Combining complete and partial encounters gave 7.00%. None of the 64 repeats met the 5% target on that combined set.

[Plan](PROJECTION_PEAK_PLAN.md) · [280 summary rows](metrics/projection_peak.csv) · [Analysis](../airwatch/projection_peak.py) · [Replay](../airwatch/projection_peak_study.py) · [Tests](../airwatch/test_projection_peak.py)

The [timing comparison](PROJECTION_PEAK_INTERVAL.md) applies these boundaries at every plausible alignment in the simulated interval.

## Calibration

We used the original unshifted Guarded panel and shared timing for all fits. The [window boundary](PROJECTION_COMMON_THRESHOLD.md) used the individual scores. For a complete encounter we took the maximum norm over its three windows. For a nonempty encounter we took the maximum over its one to three usable windows. A maximum above the cutoff means at least one warning in that encounter. Each fit excluded the first descending score whose inclusion would exceed the 5% budget. We retained ties together.

| Calibration unit | Original observations | Above boundary | Boundary, rounded |
|---|---:|---:|---:|
| Usable window | 11,102 | 555 | 5.579 |
| Complete encounter | 3,445 | 172 | 6.275 |
| Nonempty encounter | 3,839 | 191 | 6.988 |

A separate complete-encounter fit for each target passage excluded its recordings from calibration. These boundaries ranged from 6.024 to 6.581. The exclusion applies only to threshold estimation. The detector was developed on all nine passages.

## Control results on different reports

The [64 repeats](PROJECTION_REPEATS.md) changed the target reports while retaining the recordings and timing estimates. Each result below is a mean of within-panel percentages under shared timing. The last two columns count panels meeting the 5% criterion. Each row uses the same fixed threshold for the complete and partial subsets of a given passage.

| Calibration unit | Complete (%) | Partial (%) | Nonempty (%) | Complete passes | Nonempty passes |
|---|---:|---:|---:|---:|---:|
| Window | 8.25 | 30.65 | 10.22 | 0 / 64 | 0 / 64 |
| Complete encounter | 4.84 | 29.45 | 7.00 | 38 / 64 | 0 / 64 |
| Nonempty encounter | 2.76 | 28.79 | 5.04 | 64 / 64 | 33 / 64 |
| Complete, other eight passages | 5.34 | 29.62 | 7.47 | 21 / 64 | 0 / 64 |

A mean below 5% therefore did not ensure that an individual repeat met the target. At the complete-encounter boundary, complete rates ranged from 3.30% to 6.66%. The mean of the nine passage rates was 8.63%. At the nonempty boundary, averaging over nonempty encounters still left a substantially higher rate in partial encounters. Empty encounters remained in the coverage counts throughout.

## Response to a 25 m displacement

New warnings require a quiet complete control with identical report membership. At the complete-encounter boundary, a forward shift warned on 337 of 3,273 eligible encounters in the original panel. The repeat mean was 10.88% of eligible encounters and 6.86% of all 5,280 scheduled encounters. A rightward shift warned on every eligible encounter. With an additional 100 ms of age the mean forward response among eligible encounters fell to 8.41%.

On encounters eligible at both the window and complete-encounter cutoffs, the latter lost a mean of 189.55 forward responses and added none. That difference was 5.90 percentage points on common eligible encounters. Under nonempty calibration the corresponding loss relative to the window rule was 320.77 responses, or 9.99 points. A higher cutoff also makes more controls quiet, so comparing raw event counts alone obscures these losses.

These secondary analyses leave the primary cutoff unchanged. A calibration on complete histories cannot specify a warning rate for partial histories without further evidence. The repeats assess different simulated reports on the same recorded passages.

## Verification and reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_peak
python -B -m airwatch.projection_peak_study Results/projection-repeats.sqlite Results/common-transfer.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/peak.sqlite Results/projection_peak.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains calibration membership and counts, matched maxima, missing data and decisions. Public rows include the observed extrema, sample standard deviation and Monte Carlo standard error of the repeat mean. Paired columns use the window rule as reference on common eligible histories.

An independent check sorted the original maxima, regenerated the target errors and projected the reported positions directly. It verified 24,710,400 window decisions and 1,704 public statistics and criterion counts. Three comparisons at calibration boundaries were checked against the exact archived residuals. Regression tests also reproduce the [earlier window-based encounter results](PROJECTION_COMMON_ENCOUNTER.md).
