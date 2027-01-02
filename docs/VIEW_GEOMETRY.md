# A better view of forward motion also reveals timing errors

**With exact image positions, a 25 m forward displacement triggered a new warning in 163 of 2,880 scheduled windows near the flight axis and 2,214 of 2,880 from an oblique view.** The same ten simulated paths and report histories were used in both views. Adding 100 ms of hidden delay reduced the oblique count to 1,622. The camera saw more of the motion along the course, including motion during an uncorrected delay.

These are analytical projections of points on [ten planned flight paths](VIEW_PANEL_PLAN.md). No aircraft detector, rendered frame or real flight contributes to the counts. The [separate camera recordings](VIEW_PANEL_STATUS.md) remain pending. The [original detector comparison](REPORT_PROJECTION.md) covers different paths and a narrower range of views.

[Analysis plan](VIEW_GEOMETRY_PLAN.md) · [Window counts](metrics/view_geometry.csv) · [Paired view differences](metrics/view_geometry_contrast.csv) · [Timing changes by flight group](metrics/view_geometry_lag.csv)

The [image localization analysis](VIEW_LOCALIZATION.md) relaxes the exact image assumption. With a one-unit bound on the error in the image point and nominal age correction, the oblique view gained at least 1,178 new warnings per 2,880 scheduled windows. The bound assumes correct association and availability.

The [signed distance calculation](VIEW_BEARING.md) uses these same reports. An oblique camera increased the median absolute response of the distance from the bearing plane to a 25 m forward shift from 3.48 to 15.74 m.

The [first-warning analysis](VIEW_ONSET.md) uses the same ten paths with the displacement starting six seconds into each history. By four seconds after a 25 m forward step, 693 of 960 histories had an incremental warning obliquely and 58 near the flight axis.

## How the cameras differ

For each flight, place two simulated cameras at the same height and the same distance from the aircraft at 8 s. Keep their aim fixed for the full 16 s. Both use a 16.5° horizontal field of view and 1,280 × 720 pixels. The angle between the viewing ray and the horizontal course axis spans 5.4–13.6° near the axis and 30.7–49.9° at the oblique site. Range histories vary after moving the camera. Each view is scored on its own.

Each flight has 96 simulated 1 Hz histories of 12 reports. Average the signed two-dimensional offsets across each of three disjoint four-receipt windows. At least two comparisons must be present. Warn at a norm of five or more after scaling the average by 1,000 divided by focal length in pixels. A **new warning** requires a quiet usable control and a warning after displacement on exactly the same included packets. An unshifted warning that persists adds no credit. A change that silences a warning is recorded separately.

Of 2,880 scheduled windows per condition, the same 37 lacked enough packets throughout. All 2,843 remaining windows had identical packet inclusion across the two views, five clocks or error settings and five displacements. Image measurements are assumed available whenever needed. The 98.7% comparison availability here describes packet loss alone.

## Nominal age correction

Correct for 500 ms of report age. Retain hidden ±50 ms jitter, correlated position noise and random loss. The table counts scheduled windows, with 2,880 in each denominator. The first row shows unshifted warnings. Each other row shows newly triggered warnings.

| Report position | Near axis | Oblique | Oblique minus near, percentage points |
|---|---:|---:|---:|
| Unchanged | 82 | 88 | +0.21 |
| 25 m ahead | 163 | 2,214 | +71.22 |
| 25 m behind | 194 | 2,199 | +69.62 |
| 25 m right | 2,758 | 2,661 | −3.37 |
| 25 m left | 2,761 | 2,696 | −2.26 |

For the forward displacement, 2,054 windows newly warned only at the oblique site, three only near the flight axis and 160 at both. All ten flights favored the oblique site. The difference ranged from 68.71 to 74.00 percentage points after dropping one flight at a time and from 66.54 to 76.09 after dropping one aircraft type. These ranges describe sensitivity to panel composition. Repeated loss and error schedules do not create independent flights.

Requiring both unshifted views to be usable and quiet left 2,746 comparable windows. The shift triggered 160 warnings near the axis and 2,205 at the oblique site on this common subset. Its 74.47 percentage point difference answers a narrower question.

With an exact report epoch and no positional error, the same forward shift gave **zero** new warnings near the axis and 2,196 at the oblique site. Noise sometimes pushes a small residual above threshold. There is no general guarantee that the noiseless response bounds the response with report error.

## Why an extra 100 ms matters

To first order, if the state is older than assumed by $\delta t$ and horizontal speed is $v$, the horizontal change along the course is approximately $d-v\delta t$, where $d$ is the signed injected shift. A 100 ms error corresponds to 3.2–7.7 m of horizontal travel here. This approximation ignores vertical motion and turning. The experiment projects the full simulated trajectory.

| Oblique view | Unshifted warnings | New, 25 m ahead | New, 25 m behind |
|---|---:|---:|---:|
| Geometry only | 0 | 2,196 | 2,189 |
| Position noise, exact epoch | 86 | 2,218 | 2,218 |
| Nominal age correction | 88 | 2,214 | 2,199 |
| Hidden extra 100 ms | 133 | 1,622 | 2,633 |
| Receipt time alone | 2,762 | 26 | 81 |

With 100 ms more delay, the oblique comparison lost 605 new forward warnings and gained 13. Every flight produced fewer. The opposite sign had a different pattern. The increase of 434 rearward warnings came from four faster flights. Five slower flights had fewer and one tied.

**Exploratory breakdown.** The two speed bands were examined after seeing the aggregate result. At 72–77 m/s, new forward warnings went from 600 to 102 across 1,152 scheduled windows. New rearward warnings went from 583 to 1,060. At 32–44 m/s the corresponding counts went from 1,614 to 1,520 forward and from 1,616 to 1,573 rearward across 1,728 windows. Restricting the slower group to 1,561 windows with quiet controls under both clocks changed the rearward comparison to 1,558 versus 1,560. A rising control warning rate can shrink the opportunity for a new warning. Midpoint distance was set to 43 s of travel, so speed, range and aircraft type vary together.

Receipt time alone was especially misleading. A 25 m forward change **cleared 2,473** unshifted warnings at the oblique site and created just 26. Only 81 windows had quiet controls in both views. A mismatch becoming smaller after displacement is possible when displacement and age error have opposite effects. These calculations cannot attribute disagreement to a navigation fault.

## Reproduce the analytical results

The [projection code](../airwatch/view_geometry.py) uses relative coordinates and independently integrates the ten turns. The [timing code](../airwatch/view_geometry_lag.py) pairs decisions under the two age conditions. No scene assets, network access, trained models or engine installation are required. Run these commands from the repository root with Python and NumPy.

```powershell
python -B -m airwatch.view_geometry
python -B -m airwatch.view_geometry_lag
python -B -m unittest airwatch.test_view_geometry airwatch.test_view_geometry_lag airwatch.test_view_panel_stats
```

These commands recompute all 82 aggregate rows and check them against the public tables. The [figure generator](../airwatch/view_geometry_figure.py) also needs Matplotlib and a fresh output filename.

```powershell
python -B -m airwatch.view_geometry_figure Results/Ideal-views.pdf
```

The [independent local check](../airwatch/view_geometry_audit.py) projected the original frozen absolute coordinates with the testbed lens and recomputed packet masks and vector means. Across 144,000 scheduled decisions all masks and warnings agreed. The maximum absolute difference in a scaled residual component was below $10^{-11}$. The archive retains masks, signed residuals, units, source hashes and links to the original packet schedules. The local verification requires the private freeze and a future UTC deadline.

```powershell
python -B -m airwatch.view_geometry_audit Results/ViewStudy Results/ViewChecks.npz --proof DESIGN_SHA256 --until YYYY-MM-DDTHH:MM:SS+00:00
```
