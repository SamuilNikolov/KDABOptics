# Viewing geometry and hidden state age

**A sideways view made the camera more sensitive to a discrepancy. It did not tell us what caused it.** The learned fusion screen released many more false responses when the motion was more transverse than in its training set. Do not enable this score in the runtime.

[Controlled-angle counts](metrics/pulse/geometry_control.csv) · [Weather replay counts](metrics/pulse/geometry_weather.csv) · [Main 1 Hz study](COHERENCE.md)

## What the camera can distinguish

Simulate one target with constant speed 60 m/s and fixed altitude 80 m above the camera. At the eight-second reference epoch, slant range is 1,800 m. Vary the fraction of velocity perpendicular to the line of sight from 10% to 100%. The range evolves before and after the reference epoch. These are 30 Hz synthetic rays with independent Gaussian noise in the three unit-vector components (standard deviation 0.02° converted to radians), normalized to unit length. They are not detector outputs. The same 180 timing draws, optical noise draws, 1 Hz queries, packet losses and 30 m shifts are used for each geometry. The camera-supported candidate and the fitted rules are unchanged.

For each geometry and draw under a change in API delay, compare two distinct simulations.

1. The position moves 30 m backward along the direction of travel starting at the selected onset.
2. The position starts representing the aircraft 0.5 s earlier, with unchanged clocks, measurement errors, reported velocity and optical observations.

At constant speed, 60 × 0.5 = 30. The simulations give identical positions. **All 720 pairs produced exactly the same stored first-response summaries**, including non-responses. A rule accepting one explanation from those measurements alone will accept the other. Acceleration, a turn or a trustworthy independent measurement of state age can change the available evidence. This construction does not test those cases.

## What changed when the view widened

The table uses the original fitted fusion score at first response. Counts in each column are out of 180. Paired shift successes require correct sign, verified link, a silent matching control and a decision after the imposed onset. The hidden-age column counts every response on the equivalent stale state with no artificial position displacement. The last three columns use the separate shared timing fault, which adds 0.16–0.64 s to both timing paths.

| Transverse motion at 8 s | API delay, forward success | API delay, backward success | Equivalent stale-state releases | Shared delay false controls | Shared delay forward success | Shared delay backward success |
|---|---:|---:|---:|---:|---:|---:|
| 10% | 14 | 4 | 4 | 3 | 2 | 51 |
| 20% | 94 | 62 | 62 | 39 | 13 | 77 |
| 50% | 113 | 115 | 115 | 84 | 16 | 55 |
| 100% | 111 | 113 | 113 | 84 | 16 | 53 |

The specific fusion score increased backward success by 60.56 ± 3.92 percentage points from 10% to 100% with the API-only delay. The unscreened response increased by 10.00 ± 3.00 points. Uncertainty is one paired standard error across 60 groups of three timing offsets. A larger score change than the underlying response change suggests checking how the learned rule uses angle.

## Follow-up after seeing the failure

The largest usable minimum transverse fraction among the fitting candidates was 0.175. This feature summarizes a trajectory, unlike the nominal fraction at eight seconds. The zero sentinel for missing usable rays is included in the fitted range. The following variants are exploratory, designed after seeing the broadside results.

- **No lever** removes the minimum transverse fraction from fitting, calibration and inference.
- **Speed evidence only** (`no_geometry`) removes that fraction, optical information and coverage. Zero coverage also zeroes the terms involving the optical position residuals. Camera speed and agreement with the velocity estimate remain.
- **No optical levels** removes the two optical residual inputs but retains geometry and camera speed.
- **Support switch** uses the existing report score and its own cutoff outside the observed range of the transverse feature. Inside that range it uses the existing fusion decision. This is a sensitivity test, not a separately calibrated policy.

| First-response method | Broadside shared false / 180 | Broadside API backward success / 180 | Weather shared false / 1,800 | Weather shared paired successes / 3,600 | Weather severe false / 1,800 |
|---|---:|---:|---:|---:|---:|
| Report | 4 | 6 | 10 | 596 | 895 |
| Fusion | 84 | 113 | 13 | 637 | 949 |
| No lever | 15 | 17 | 12 | 604 | 912 |
| Speed evidence only | 4 | 8 | 11 | 598 | 911 |
| No optical levels | 84 | 113 | 14 | 635 | 950 |
| Support switch | 4 | 6 | 10 | 624 | 940 |

Removing the transverse feature reduced false releases and substantially reduced true detections. Eliminating optical level measurements alone did little. The switch avoided the broadside false-response increase, but still released 940 severe hidden-age controls. All weather comparisons use exploratory batches 180–359 only. No method was promoted or substituted in the reserved study.

## Reproduce

Use the fitted and calibration cache from the [study plan](COHERENCE.md) plus 180 completed exploration batches and an unused output directory. Only synthetic rays are needed for the angle sweep. The weather comparison uses previously captured camera results.

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(20).ToString('o')
python -B -m airwatch.geometry_screens Results/Recognition/weather/screen Results/angles --end 360 --count 180 --until $until
python -B -m unittest airwatch.test_geometry_control airwatch.test_geometry_screens
```

The [paired replay](../airwatch/geometry_control.py) checks the equivalence at runtime. The [feature comparison](../airwatch/geometry_screens.py) uses the original fitting draws and the same 1% per-profile calibration target for refitted rules. In the geometry CSV, `successes` is the count of the named event, including false responses. `backward_release` counts raw releases before checking identity, timing or paired silence. It is interchangeable with the exact 0.5 s stale-state control only in the API-only case tested for equivalence. The change is relative to 10% motion for each method. Weather changes are relative to the original unscreened gate.
