# Can repeated bearings resolve a horizontal displacement?

**With no injected offset, the median length of the fitted horizontal displacement was 72.65 m.** This is the result after combining all included reports in a complete replay. A fit over just four scheduled receipts gave a median of 276.84 m. A small error in the [one-dimensional bearing measurement](PROJECTION_BEARING.md) can coexist with a large error in a two-dimensional estimate.

[Plan](PROJECTION_VECTOR_PLAN.md) · [Results](metrics/projection_vector.csv) · [Calculation](../airwatch/projection_vector.py) · [Replay](../airwatch/projection_vector_study.py) · [Tests](../airwatch/test_projection_vector.py)

## What the camera measures

For each horizontal unit bearing $b_i=(b_{E,i},b_{N,i})$ from the selected aircraft image, let $a_i=(b_{N,i},-b_{E,i})$. The signed distance from the reported position to the observed bearing plane is $z_i=a_i(p_i-c)$ in meters, using horizontal coordinates. We retained the original distance sign before any correction for approaching motion.

We stacked the rows $a_i$ into $A$ and fitted a single east and north displacement $d$ by minimizing $\|Ad-z\|_2$. The fit has no access to the true course or a second version of the reports. We used the simulated injection only to evaluate the fit. A changing course could make the injected vector vary, so we used its mean on the participating reports and recorded its largest deviation from that mean. All deviations were below one micrometer in these replays.

If all bearings are parallel, the equations determine only one component. With nearly parallel bearings, small changes in signed distances can produce large changes in the other component. The ratio of largest to smallest singular value of $A$ measures the conditioning of this fit. A value of one gives equal sensitivity in both directions. The ratio alone gives no error bound in meters.

## More time helped, but the bearing changed little

Guarded with shared timing had 3,445 [complete histories](PROJECTION_ENCOUNTER.md), 394 partial histories and 1,441 without evidence. Only the complete histories entered this comparison. Each of the three blocks had at least two valid reports. The combined fit used all participating pairs. We included both quiet and warned histories. Every eligible fit had numerical rank two.

| Unshifted reports | Individual blocks | Complete replays |
|---|---:|---:|
| Number of fits | 10,335 | 3,445 |
| Median condition number | 294.60 | 78.21 |
| 90th percentile condition number | 463.47 | 127.58 |
| Median vector error, m | 276.84 | 72.65 |
| 90th percentile vector error, m | 813.58 | 195.12 |
| Median error after omitting one passage, m | 236.30–285.95 | 69.20–75.12 |
| Median error after omitting one aircraft seed, m | 227.82–291.72 | 66.59–75.40 |

Combining the three blocks reduced the error relative to the median of the three individual errors in 3,136 of 3,445 histories (91.03%). The percentiles in the table pool all eligible fits. The omission ranges describe nine passages and five aircraft seeds. The histories are repeated report simulations on fixed images.

## A paired change can look almost perfect

Holding the images and participating reports fixed, a constant horizontal shift $h$ changes the vector of signed distances from $z$ to $z+Ah$. When $A$ has full column rank, the new least-squares solution is the old solution plus $h$. Consequently subtracting the two fitted solutions recovers the injection even when the unshifted fit is far from zero. The same algebra explains the identical absolute error percentiles at all four 25 m shifts to the precision shown.

All masks agreed between the controls and 25 m shifts. Every paired difference recovered the injection to within one micrometer. A live observer has only one of these streams. To check the direction of that single fit we counted positive dot products between the fitted displacement and the injection. This criterion requires an angle below 90 degrees. It does not require the correct magnitude.

| Change | Complete fits in the correct half-plane | Fraction |
|---|---:|---:|
| 25 m ahead | 2,100 / 3,445 | 60.96% |
| 25 m behind | 1,998 / 3,445 | 58.00% |
| 25 m right | 3,259 / 3,445 | 94.60% |
| 25 m left | 3,291 / 3,445 | 95.53% |

The result concerns this unregularized constant-offset fit on the simulated near-axial approaches. No new warning rule was adopted. The fit requires the reported positions and cannot supply independent optical ground truth or identify a cause.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_vector
python -B -m airwatch.projection_vector_study Results/bearing.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/vector.sqlite Results/projection_vector.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay checks the original three private archives and requires fresh outputs. Each private row retains the report masks, east and north estimates, two singular values, mean injection and maximum change from that mean for three blocks and the complete history. The largest singular value times the number of participating reports times double precision machine epsilon gives the rank tolerance. Missing or rank-deficient estimates remain undefined. The public block rows count eligible blocks in complete histories only. The last two comparison counts refer to histories with all four estimates. Quantiles use linear interpolation.

An independent QR calculation reconstructed the fits, using the triangular factor to obtain both singular values. It checked all 844,800 slots, including unavailable results, and reproduced all 2,400 fields in the 80 public rows. The largest absolute difference from the stored estimates and diagnostics was below 0.000001 in their respective units.
