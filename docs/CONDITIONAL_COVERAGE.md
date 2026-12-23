# Can we report a useful lower bound when measurement errors change?

[Refit895](ONSET_REFIT.md) covered 95.75% of measured analytical transfer changes with a pooled allowance. Coverage fell to 80.41% when the scale of a persistent position error doubled, even though the observed trajectory retained the same underlying motion. The estimate of step uncertainty comes from smooth residuals on each side. A scale transition can look exactly like a spatial offset and leave small residuals on both sides. The original development results prompted this follow-up, so this is a reanalysis. No field calibration or blind validation is implied.

## Development protocol

Keep the same alerts, split assignments, timing segment and credited first responses. Focus on Linked, Optical and the separate ENU report fit. Use only the originally designated analytical calibration half for all parameter choices. Fit each model separately, using the same eligible paired first alerts as Refit895. Exclude radial-only interventions, ramps and controls. Within each sensor profile, pool both families, both delays and all eligible abrupt changes. Include late decisions, wrong directions and wrong splits.

Compare five radius rules, in metres, for a fitted scale s.

| Rule | Radius | Calibration |
|---|---|---|
| Pooled | k s | Existing overall empirical 95th percentile |
| Worst profile | k s | Largest of eight profile-specific 95th percentiles |
| Constant | b | Largest of eight empirical error 95th percentiles |
| Floor | max(b, k s) | Search integer b from 0 to 30 m |
| Quadrature | √(b² + (k s)²) | Same grid |

For each trial floor find the smallest nonnegative multiplier meeting the 95th empirical percentile criterion in *every* calibration profile. For the maximum rule, set the needed multiplier to zero for each error already inside the floor, otherwise use error divided by fitted scale. For quadrature use the square root of the remaining squared error divided by fitted scale. Apply the same higher order statistic used for the original study. Round outwards by a numerical tolerance. Minimize mean radius over calibration examples, breaking ties by smaller floor. Do not use the actual profile when forming an online bound.

Report for each method and setting the number of covered first measurements, zero-excluding bounds, bounds that both cover the target and exclude zero, and the size of the allowance. Also report the count of incorrect signed vertical exclusions on the ENU fits for lateral changes where geographic vertical displacement is exactly zero. For camera observations use the factors unchanged, including on squalls. Keep the repeated recordings and sensor draws explicit. A large radius can cover many targets yet fail to distinguish any meaningful discrepancy. Compare that tradeoff directly. Never use the resulting bounds to assign a cause to the discrepancy.

## Development reanalysis

[Measured outcomes](metrics/allowance_899/summary.csv) · [Fitted parameters](metrics/allowance_899/manifest.json)

The Linked fit uses 40,628 calibration measurements. The following results are on the analytical transfer set and a separate check on previously studied image tracks. Coverage is conditional on a checked first measurement with sufficient history. Each row uses the same 40,040 analytical and 3,520 image estimates. The final column counts image measurements for which the region both covers the known target and excludes zero displacement.

| Radius rule | Analytical mean radius | Analytical coverage | Worst analytical profile | Image mean radius | Image coverage | Both on images |
|---|---:|---:|---:|---:|---:|---:|
| Pooled | 7.30 m | 95.75% | 80.41% | 5.95 m | 90.77% | 3,189 |
| Worst profile | 12.46 m | 99.29% | 97.18% | 10.15 m | 98.78% | 3,378 |
| Constant | 9.62 m | 98.46% | 94.29% | 9.62 m | 99.06% | 3,440 |
| Floor | 9.16 m | 98.38% | 94.34% | 9.06 m | 98.69% | 3,447 |
| Quadrature | 9.23 m | 98.32% | 94.36% | 9.16 m | 98.81% | 3,451 |

The Linked floor is approximately max(9 m, 2.092 s), where s denotes fitted scale in metres. For a doubling of error, coverage improved from 4,537 to 5,410 of 5,642 analytical first measurements and from 660 to 911 of 937 image measurements. On the squall subset of those image measurements it rose from 276 to 394 of 406. Conversely, under intermediate 6 m noise it covered only 92.5% on the smaller heavy-rain subset. The floor addresses a specific failure. It does not guarantee per-condition coverage. It is large compared with many of the shifts of interest.

The separate ENU floor is approximately max(10 m, 2.571 s). For a 25 m lateral shift and doubling of measurement errors, wrong exclusions of zero vertical displacement fell from 15 to 1 of 257 analytical responses and from 13 to 1 of 183 image responses. These counts evaluate the **report fit** and cannot establish independent height accuracy. The experiment excludes drops, missed detections, unverified matches, purely radial shifts and drift from the coverage denominator. It provides no evidence for detecting a shift when the alert itself is absent.

```powershell
python -m airwatch.allowance_report "Results/Recognition/weather" --publish "Results/Recognition/weather/Allowance899Tables"
python -m airwatch.check_allowance
```

The checker reconstructs the conditional denominators from both earlier archives, verifies the calibration counts and reconciles the weather breakdown. Missing subgroups with zero measured examples are omitted. The 252,564 checked values count repeated fits, including calibration. The camera observations are shared across report draws and the number of distinct recordings is 24.

## Receiver ranges

```sh
python -m airwatch.receiver --bounds --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
```

This adds the refit and contrast fields and emits `reports[].first_bounds` only on the first Robust 4.5 indication of a continuous segment. A missing fit remains unavailable for that segment. It cannot be replaced by a later overlapping decision. A gap or changed link starts a new segment. The calculation uses the frozen floor and worst-profile parameters with the ordinary refit history. It has no access to the true profile, onset or aircraft position. The label `worst` refers to the largest profile multiplier on calibration, not the larger of the two resulting intervals on each example.

* `optical_disagreement` contains the right and up projections of the Linked transverse estimate.
* `reported_step` contains the ENU trajectory discontinuity. Its vertical component is not an independent optical altitude measurement.
* `magnitude_m` gives the minimum and maximum over the timing segment after expanding by the empirical radius. Component extrema need not occur at the same delay. All fields describe conditional sensitivity to this measurement model and an assumed ±250 ms change in timing.

The portable squall's first optical floor range is 16.54 to 37.41 m, with +1.26 to +19.48 m on its optical up axis. The heavy-rain radial replay emits no such result because the detector remains silent. Both CLI replays retained every pre-existing output after removing the optional diagnostic fields. No online bounds are used to alter attribution or detection.
