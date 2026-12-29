# Planning a second camera for aircraft moving away

**Two cameras 250 m apart can still have a poor stereo angle.** In the simulation an across-runway baseline failed the one-degree angle requirement throughout both jets' broadside passes. An along-runway baseline failed throughout both receding jet passes. A 250 m baseline pointing 8° clockwise from true north kept all ten simulated passes above the angle threshold. This is a geometry calculation for a proposed testbed, without new image detections or site validation.

[Per-view geometry and pixel sensitivity](metrics/aspect_survey.csv) · [Bearing search](metrics/baseline_survey.csv) · [Acquisition planning code](../airwatch/aspect_survey.py)

## Design before rendering

Keep the first camera at the simulated research-park roof. Use the straight downwind portion of each of five existing circuits. Center one 16 s window near the minimum slant range and end a second window two seconds before the turn onto base. At 30 Hz that gives 480 slots per window. Broadside median radial speed was within 0.06 m/s of zero. The receding views moved away at median rates from 36.1 to 79.2 m/s. The along-track direction is reversed with respect to runway 07L. A later scoring run needs to preserve this sign convention.

For each eye, center the azimuth and elevation extents of the simulated reference point. Fit a fixed 1280 by 720 rectilinear view to keep that point in the central 70% of the sensor. The detector has not yet seen these views. A reference point in the frame does not imply an aircraft is resolved or fully visible.

| 250 m baseline | Broadside eligible / 2,400 | Receding eligible / 2,400 |
|---|---:|---:|
| Across the runway | 1,440 | 2,400 |
| Along the runway | 2,400 | 1,440 |

At each reference point, perturb one of the four stereo pixel coordinates at a time by ±0.5 pixel and rerun the ray intersection. Every failed control remains unavailable. For the receding 737 with the across-runway baseline, the 95th percentile absolute range change was 14.98 m at a median range of 8.47 km. For the receding C172 it was 1.56 m at 3.16 km. These values measure response to chosen perturbations. They do not estimate a detector's error distribution.

## A fixed alternative

Test 360 whole-degree bearings at each of eight lengths. Keep the second camera at the same height as the first. Maximize the minimum angular separation over all 4,800 simulated positions. The neighboring minimum also tests offsets of up to five whole degrees on either side.

| Separation | Best bearing | Minimum angle | Neighboring minimum | Slots above or at 1° |
|---|---:|---:|---:|---:|
| 100 m | 9° | 0.62° | 0.50° | 2,210 |
| 150 m | 9° | 0.93° | 0.76° | 4,418 |
| 200 m | 191° | 1.24° | 1.02° | 4,800 |
| 250 m | 8° | 1.55° | 1.23° | 4,800 |
| 300 m | 8° | 1.85° | 1.50° | 4,800 |

The selected direction changes with baseline length because the second camera's distance to each path also changes. The objective only considers two-ray geometry. It ignores obstructions, available mounting sites, aircraft scale, sky visibility, synchronization and calibration errors. Co-located lenses on a single rooftop rig do not supply this separation. The next capture needs a separate synthetic station and a fresh sightline check. No real-world placement is implied.

## Local reproduction

```powershell
python -B -m airwatch.aspect_survey Results/aspect.sqlite Results/aspect_survey.csv
python -B -m airwatch.baseline_survey Results/aspect.sqlite Results/bearings.csv Results/baseline_survey.csv
python -B -m unittest airwatch.test_aspect_survey
```

Use the existing deterministic circuit files and fresh paths. The version 1 store links input hashes to view parameters and start times. Join the 9,600 slot rows to 76,800 perturbation outcomes by view and slot. Probe coordinates follow left x, left y, right x, right y, with signs ±1 for the half-pixel displacement. Values use local metres, seconds, pixels and degrees. The full 2,880-row bearing grid and source digest stay local. The published table reports the winner at each length. Changing camera layout does not create additional independent flights.
