# Rotating the axes of a 25 m displacement

**Only 59 of the 920 original forward gains persisted at all nine tested angles.** Rightward shifts produced a new warning in all 10,346 quiet controls at every angle. The rightward count exceeded the forward count within each of the nine simulated passages at every angle.

[Analysis plan](PROJECTION_COURSE_PLAN.md) · [Window patterns](metrics/projection_course.csv) · [Passage counts](metrics/projection_course_groups.csv) · [Calculation](../airwatch/projection_course.py) · [Checks](../airwatch/test_projection_course.py)

## What changed

The [simulation](REPORT_PROJECTION.md) imposed displacements along the true course or to its right. A [rooftop replay](ROOFTOP_PROJECTION.md#comparing-directions) would use reported ground track. We rotated the two displacement axes clockwise by a fixed angle at every update. For example, a 25 m shift along an axis rotated by +5° has a component of 2.18 m to the right of the true course. The unshifted positions, report ages and optical observations stayed fixed.

The experiment reuses 55 recordings of nine development passages. Each recording supplies 96 histories of three windows. Of 15,840 scheduled windows, 11,102 were usable and 756 warned on unmodified reports. No rotation changed report membership or availability. This left the same 10,346 quiet controls for both directions throughout.

## Which windows changed

The forward column counts new warnings on quiet controls. Retained, lost and added refer to membership in the original set of 920 forward gains. The last five columns give the difference in gains, right minus forward, in percentage points. Scheduled uses all windows. Quiet uses only common quiet windows. Equal averages the nine passage differences per scheduled window. The last two columns give the smallest and largest pooled scheduled differences after omitting one passage at a time.

| Rotation (°) | Forward | Retained | Lost | Added | Scheduled | Quiet | Equal | Omit min | Omit max |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| −10 | 863 | 123 | 797 | 740 | 59.87 | 91.66 | 53.37 | 51.95 | 64.40 |
| −5 | 580 | 370 | 550 | 210 | 61.65 | 94.39 | 54.46 | 53.69 | 66.58 |
| −2 | 697 | 630 | 290 | 67 | 60.92 | 93.26 | 53.27 | 52.72 | 65.96 |
| −1 | 796 | 760 | 160 | 36 | 60.29 | 92.31 | 52.45 | 51.94 | 65.40 |
| 0 | 920 | 920 | 0 | 0 | 59.51 | 91.11 | 51.41 | 50.98 | 64.65 |
| 1 | 1,082 | 892 | 28 | 190 | 58.48 | 89.54 | 50.07 | 49.71 | 63.66 |
| 2 | 1,265 | 883 | 37 | 382 | 57.33 | 87.77 | 48.65 | 48.30 | 62.48 |
| 5 | 1,835 | 868 | 52 | 967 | 53.73 | 82.26 | 44.23 | 43.89 | 58.78 |
| 10 | 2,681 | 859 | 61 | 1,822 | 48.39 | 74.09 | 37.70 | 37.38 | 53.18 |

At −10° the total fell by only 57, yet 797 of the original gains disappeared and 740 others appeared. Across the nine angles, 3,474 windows warned for at least one forward shift and 59 warned for all nine. Thus a similar total can conceal a change in which windows the camera flags.

These are paired comparisons on the original histories. The values at zero refer to that one set of histories, whereas the paper also reports averages over 64 sets. The omission ranges describe the mix of passages. They are not confidence intervals. The nine rotations impose no distribution on actual course error, and persistence on this grid gives no guarantee between angles. Changing the course of the offset leaves the simulated motion, measured images and camera pose unchanged.

## How much rotation changes the warning set?

Restrict the comparison first to zero and ±1°, then add the two signs of 2°, 5° and 10° in turn. At each step **both ends** counts original forward gains that warn at both new angles. **Throughout** requires a warning at every angle sampled so far. **First loss** counts original gains that fail the latter test for the first time at this step. **Excess** counts original gains that warn at both ends but fail at an intermediate angle. The final column includes all 10,346 quiet controls, even those with no forward warning at zero.

| Outer angle (°) | Both ends | Throughout | First loss | Excess | Any sampled angle |
|---:|---:|---:|---:|---:|---:|
| 1 | 732 | 732 | 188 | 0 | 1,146 |
| 2 | 593 | 593 | 139 | 0 | 1,369 |
| 5 | 318 | 318 | 275 | 0 | 2,095 |
| 10 | 62 | 59 | 259 | 3 | 3,474 |

Of the 920 original gains, 188 failed to warn at one sign of 1°. At −1° the warning disappeared in 160 windows and at +1° in 28, with no overlap. At the widest span three windows warned at zero and both endpoints but lost the warning at an intermediate angle. One regained the warning toward −10° and two toward +10°. Thus even a check at zero and both extremes can overstate persistence. All 10,346 rightward gains persisted on every grid.

This breakdown uses only the [published frequencies](metrics/projection_course.csv) and was chosen after the nine-angle comparison. A [separate interval calculation](PROJECTION_COURSE_INTERVAL.md) found a quiet score between samples in one of the 59 forward gains retained on the full grid.

## Reproduction

~~~text
python -B -S -m airwatch.projection_course
python -B -S -m unittest airwatch.test_projection_course
~~~

Each frequency row counts windows with the same original pair count, control status and two nine-character decision sequences in ascending angle order. **Q** denotes a quiet score, **W** a warning and a dash an unavailable comparison with unchanged membership. The checker distinguishes a changed set of usable reports (**M**), loss of support (**L**), newly available comparison (**U**) and a changed set that remains unavailable (**X**). None of the latter four occurred. The separate passage file gives nine aggregate rows per angle without identifiers. Row order does not establish a correspondence across angles.

The optional private replay reads the original camera and clock archives. At zero rotation it compares each mask and residual vector to its archived value. For all nine rotations it also constructs the shifted positions from the course azimuth, divides by depth directly and verifies the aperture, report sets and decisions against the original lens and score routines. The command below checks the reconstructed frequencies against both public files. It requires the original simulation environment.

~~~text
python -B -m airwatch.projection_course --archives ARCHIVE_DIRECTORY
~~~
