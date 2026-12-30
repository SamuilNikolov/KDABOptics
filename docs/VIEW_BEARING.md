# A forward error can appear lateral in an oblique view

**Moving the camera away from the flight axis made forward displacements more visible, but changed what a signed displacement in meters meant.** With a purely forward shift of 25 m, the median absolute change in signed distance from the bearing plane was 3.48 m near the flight axis and 15.74 m obliquely. The aircraft had no injected lateral error.

This comparison uses exact image points on ten simulated paths. The two camera positions were evaluated separately. It extends the [geometry study](VIEW_GEOMETRY.md) and applies the [same distance calculation](PROJECTION_BEARING.md) used on the measured recordings. None of those recordings entered this experiment.

[Plan](VIEW_BEARING_PLAN.md) · [Per-view results](metrics/view_bearing.csv) · [Paired contrasts](metrics/view_bearing_contrast.csv) · [Calculation](../airwatch/view_bearing.py) · [Tests](../airwatch/test_view_bearing.py)

## What changes with viewpoint

The horizontal line of sight fixes one component of the discrepancy. Measure the clockwise angle $\alpha$ from the bearing to the aircraft's course after reversing the bearing for approaching motion. A forward displacement $d_F$ and a rightward displacement $d_R$ change the signed distance by

$$
\Delta z = d_F\sin\alpha+d_R\cos\alpha .
$$

This relation holds for individual reports sharing a bearing and sign convention. We average the individual contributions over the reports used in each window. At an aspect of 39°, the midpoint of the oblique geometry, a 25 m forward change contributes about 15.7 m in magnitude. A rightward change of the same size contributes about 19.4 m. Moving the camera to the opposite side of the course reverses the forward contribution. A large measured distance alone does not establish a lateral shift.

## Identical reports and motion

Both views used 2,843 of 2,880 scheduled four-report windows. Loss left fewer than two reports in the other 37. The nominal correction was 500 ms. The raw report positions included correlated errors and the actual age varied by ±50 ms. The sign of motion inferred from the reports agreed with the designed approaching or receding direction in every usable window. This test contained no broadside passages.

| Displacement | Median absolute change from control, near / oblique (m) | Median absolute error relative to lateral component, near / oblique (m) | Equal-path increase in mean absolute error (m) |
|---|---:|---:|---:|
| Unchanged | 0 / 0 | 1.60 / 1.62 | 0.05 |
| 25 m forward | 3.48 / 15.74 | 3.57 / 15.79 | 12.09 |
| 25 m behind | 3.48 / 15.74 | 3.47 / 15.73 | 12.16 |
| 25 m right | 24.76 / 19.42 | 1.60 / 5.68 | 3.78 |
| 25 m left | 24.76 / 19.42 | 1.59 / 5.59 | 3.77 |

A paired change subtracts the estimate on the unmodified reports. The absolute error compares the estimate itself with the injected lateral component. That component is zero in both forward and rearward tests. The paired change is observable only in the experiment. No shared-error cancellation can be assumed on a single incoming report stream.

On all ten paths the mean absolute error increased in the oblique view for each of the four shifts. For the rightward shift the average increase was 3.78 m. Omitting one path gave 3.75–3.81 m and omitting both paths of an aircraft type gave 3.74–3.83 m. For the forward shift these ranges were 12.08–12.11 m and 12.08–12.11 m. The omission ranges describe the particular design. No aircraft type was recognized or inferred in this study.

Even with exact timing and no position noise, the rightward change produced a median signed distance of 24.76 m near the axis and 19.42 m obliquely. With noisy but unshifted reports, adding 100 ms of hidden age increased the median absolute distance in the oblique view from 1.62 to 3.33 m. Timing and geometry influence the same observable.

## Checks

The calculation regenerates all 144,000 scheduled outcomes across five timing and noise settings, two cameras, five displacement conditions and ten paths. It verifies the original packet masks, reconstructs the distance separately from horizontal range and azimuth, and checks the angle identity for matched windows. A separate calculation used horizontal report minus optical reference positions projected onto the normal to the exact ray. All estimates agreed within one millionth of a meter, including agreement on availability, and all 75 aggregate rows were reproduced.

The first two commands use Python and NumPy. The optional third command writes a fresh local archive with the paired records, source hashes and seed for each path. The leading axes of the signed estimates are condition, path, camera, treatment, history and window. The distances retain a final axis for individual report slots. Missing outcomes remain NaN. Numerical differences within a nanometer count as ties in the path direction summary.

```powershell
python -B -m unittest airwatch.test_view_bearing
python -B -m airwatch.view_bearing
python -B -m airwatch.view_bearing --write Results/ViewBearing
```
