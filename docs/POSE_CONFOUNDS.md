# How much camera uncertainty survives a 1 Hz check?

**A camera error alone can produce a convincing discrepancy.** On the simulated short rooftop pair, an uncorrected −0.02° change in camera B's assumed heading eight seconds into the replay led to **1,488 false directions in 2,249 usable histories**. With nominal camera geometry, there were three in 2,262. Of the false directions after the change, **1,421** went from a clear, inside-the-band control to an alert on exactly the same timing history. No simulated radio displacement was present.

These are repeated perturbations of two trajectories in 20 Unreal captures. A history is a ten-report experiment with potential loss. It is not a flight. The camera in [the real recording](FLIGHT_RESEARCH.md) lacks independent pose and clock measurements. These results cannot establish the cause of a discrepancy there.

[Position and speed](metrics/pose_optics.csv) · [Timing and displacement](metrics/pose_radio.csv) · [Calibration sweep](metrics/pose_limits.csv) · [Source](../airwatch/pose_confounds.py)

The [independent landmark experiment](SURVEY_GATE.md) puts the true camera outside the proposed neighborhood. A [second test](TEMPLATE_CHALLENGE.md) changes both the background image and aircraft pixels, including a wrong-camera template and a shared coordinate error.

## Separate position accuracy from change detection

The short pair uses [simultaneous cameras](LIVE_PAIR.md) 28.28 m apart. We also tested the [registered second view](MOVING_REPLAY.md) from 29 separate two-pass recordings. Both use exact observed exposures. No timing hold or processing deadline applies in this experiment. We keep the image detections and rerun the camera-to-camera association, target choice, triangulation and velocity fit under each calibration. The [earlier calibration test](CAMERA_GEOMETRY_REPLAY.md) froze the correspondences. The changed eligibility here can alter both the numerator and denominator.

An error at 0 s affects initial association. At 8 s we keep the existing track and its history, changing the calibration used for subsequent rays only. This models a change in the **assumed** camera parameters. It does not resample the image or model how a real mount moves. The proximity audit always uses the original pixel geometry after selection.

| Short pair, error in B | Along error above 20 m / returned positions | False directions / usable histories | Newly false on previously clear controls |
|---|---:|---:|---:|
| Nominal | 0 / 180 | 3 / 2,262 | 0 |
| Spacing +1 m from start | 172 / 172 | 706 / 2,191 | 639 |
| Heading −0.02° from start | 152 / 184 | 245 / 2,513 | 211 |
| Heading −0.02° at 8 s | 75 / 179 | 1,488 / 2,249 | 1,421 |
| Focal length −1% from start | 15 / 163 | 1,037 / 1,629 | 991 |
| Focal length −1% at 8 s | 5 / 180 | 86 / 2,272 | 38 |

There were 240 scheduled positions and 5,120 scheduled histories per row. A long-lasting error can move absolute positions throughout the recording and partly cancel in the change statistic. Conversely, the two-window statistic uses **speed** as well as position. For the sustained −1% focal error, the 90th percentile of absolute forward speed error increased from 6.44 to 8.45 m/s despite only 15 positions exceeding 20 m. Changes in optical association and support can contribute. No one variable explains every alarm.

We use the [measured-time simulation](AGE_PROVENANCE.md) with ages from 0–800 ms, shared tag bias up to ±300 ms, ±50 ms tag noise, ±0.5 s of shared camera clock offset, 15% loss, 3 m correlated coordinate noise and 1 Hz snapshots. The comparison uses reports in seconds 2–6 and 10–14. Forward speed must be at least 8 m/s for three or more samples per window. The answer is a **change** in report minus camera position along the runway. A constant translation can vanish entirely at constant speed. The timing input is hypothetical. Each age and loss history is reused for the same aircraft across scenarios. The two-window test is conditional on a fixed target choice independent of the radio.

The [full-pass comparison](PERSISTENT_GAP.md) measures that cancellation directly and evaluates an absolute alternative with independently bounded time. The [time reliability study](ABSOLUTE_CLOCK.md) intentionally breaks those bounds.

## Require agreement across camera hypotheses

The new rule requires the same optical track pair and a usable timing interval under every candidate calibration. It takes the minimum lower endpoint and maximum upper endpoint across those candidates. A direction is returned only if this whole range reaches or exceeds +20 m on the positive side or −20 m on the negative side. A fully interior range is clear. A range touching both sides of a threshold is unresolved. A missing fit or changed track withholds the entire comparison.

The full grid includes the nominal camera and the following changes, one at a time in each direction. B heading changes by 0.02° or focal length changes by 1%, each at either 0 s or 8 s. Camera spacing changes by 1 m from the start. Each row below adds ten hypotheses at the indicated fraction of those amounts, retaining every earlier one. For example, the 10% row tests ±0.002°, ±0.1% and ±0.1 m.

| Short pair | Hypotheses | Usable / 5,120 | False | Inside | Unresolved | Correct −40 m | Correct +40 m |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nominal | 1 | 2,262 | 3 | 2,170 | 89 | 2,237 | 2,195 |
| 10% | 11 | 2,144 | 0 | 1,915 | 229 | 2,067 | 1,992 |
| 25% | 21 | 2,088 | 0 | 1,464 | 624 | 1,883 | 1,669 |
| 50% | 31 | 1,715 | 0 | 348 | 1,367 | 1,223 | 761 |
| 100% | 41 | 1,359 | 0 | 0 | 1,359 | 624 | 29 |

The last row cleared **zero** healthy controls. The drop in false directions came at the cost of withholding or deferring every healthy comparison. All 1,359 usable histories still classified ±120 m in the correct direction. These came from 15 of 20 takes. The grid deliberately includes the correct calibration. This does not validate an error guarantee for an unknown camera, continuous parameter ranges, combined errors or a biased reference. The grid is an offline diagnostic. Running 41 complete fits per record is outside the performance measurement.

On the separately registered views the full grid kept 4,067 of 7,424 histories across 18 of 29 takes. It cleared 3,023 controls, left 1,044 unresolved and identified 3,886 backward and 3,130 forward 40 m cases. Range, camera spacing, flight path, aircraft, coverage and the capture method all differ. This comparison cannot isolate the effect of one change.

## Implications for collection

Measure both camera locations independently. Establish field of view and orientation with stationary, surveyed features across the frame. Watch those features throughout the run for changes in registration. Record synchronized frame times and independent information about report age. Keep the tested aircraft out of that calibration fit. The [single-view analysis](FOCAL_AMBIGUITY.md) demonstrates the separate problem of unknown zoom. The grid values here are experimental settings, not survey tolerances for deployment.

## Reproduction

Use `python -B airwatch/check_pose_confounds.py` to check the public counts and nominal controls. The [moving replay requirements](MOVING_REPLAY.md#reproduction) apply to regeneration. Provide the 20 original simultaneous records and 29 stabilized detector outputs, not the original unprocessed camera folders. Choose fresh result prefixes. The default experiment writes independent error rows plus one envelope over only the nominal and ten full-size perturbations. The precision run includes the intermediate settings described above.

```powershell
python -B -m unittest airwatch.test_camera_geometry_replay airwatch.test_pose_confounds
$sets = Get-ChildItem Results/LivePairs,Results/MotionRun -Directory | Sort-Object FullName | Select-Object -ExpandProperty FullName
python -B -m airwatch.pose_confounds Results/geometry @sets
python -B -m airwatch.pose_confounds Results/geometry @sets --precision
```
