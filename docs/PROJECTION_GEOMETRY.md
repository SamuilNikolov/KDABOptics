# Why direction matters in the KDAB recordings

**A 25 m forward displacement produced an ideal image shift below the warning threshold in 160 of the 165 recording windows. A 25 m rightward displacement exceeded it in all 165.** The line of sight was close to the aircraft's course throughout this panel. The strong directional contrast in [the detector replay](REPORT_PROJECTION.md) therefore describes this camera placement and these motions. It cannot establish a general advantage for detecting cross-track errors.

[Analysis plan](PROJECTION_GEOMETRY_PLAN.md) · [720 aggregate groups](metrics/projection_geometry.csv) · [Geometry code](../airwatch/projection_geometry.py) · [Replay](../airwatch/projection_geometry_study.py) · [Public arithmetic check](PAPER_EVIDENCE.md#verify-the-public-evidence)

## What the camera could see

We sampled three fixed reference times in each of 55 simulated recordings, before expanding the 96 report schedules. Nine underlying passages of five simulated aircraft seeds recur across weather and camera configurations. The simulated points were 1,024–3,150 m from camera A. The acute angle between the 3D viewing ray and the horizontal course was **5.16–12.39°**. The angle to the perpendicular rightward axis was **77.66–84.85°**. No passage tested a side-on view of forward motion.

For the rectilinear camera, let a target have camera coordinates $(X,Y,Z)$, with positive depth $Z$ and positive $Y$ downward. A displacement $(d_X,d_Y,d_Z)$ changes the normalized image position by

$$
\Delta q = \left(\frac{X+d_X}{Z+d_Z}-\frac{X}{Z},\quad
                    \frac{Y+d_Y}{Z+d_Z}-\frac{Y}{Z}\right).
$$

The ideal shift is $1000\lVert\Delta q\rVert$. Multiplying the norm by focal length in pixels gives pixel movement. A purely radial displacement leaves the ratios unchanged while depth stays positive. Here a +25 m forward change spanned 0.72–5.37 scaled units and a +25 m rightward change spanned 7.91–23.74. The fixed cutoff is five.

These are noiseless point projections at 4, 8 and 12 s. The actual decision uses a vector mean across available pairs, with report errors, timing uncertainty and independently measured optical anchors. A warning can therefore occur even when the ideal midpoint displacement is below five. We computed the geometric labels after scoring, with no change to association, threshold or missing outcomes.

## Measured response on matched reports

Guarded with the shared timing correction, fixed threshold and +25 m shifts. A quiet pair is a previously silent, usable control window with the same included packets under the shift. Both directions retained identical packets at this displacement. The table counts a newly triggered warning once per quiet pair.

| Midpoint slant range | Underlying passages | Scheduled | Usable | Quiet pairs | New forward | New rightward | Median ideal movement, forward / right |
|---|---:|---:|---:|---:|---:|---:|---:|
| Below 1 km | 0 | 0 | 0 | 0 | — | — | — |
| 1 to below 2 km | 6 | 7,680 | 4,072 | 3,587 | 873 (24.3%) | 3,587 (100%) | 31.6 / 185.9 px |
| 2 to below 3 km | 4 | 7,200 | 6,080 | 5,809 | 47 (0.8%) | 5,809 (100%) | 14.1 / 127.0 px |
| 3 km or farther | 1 | 960 | 950 | 950 | 0 (0%) | 950 (100%) | 10.5 / 116.0 px |

A passage can contribute windows at different ranges. The last row comes from **one passage**. Range, aspect, apparent size, focal length and aircraft are confounded. The difference between the two middle rows cannot identify an independent effect of distance. Nor can increasing resolution recover motion exactly along a viewing ray.

Grouping the same forward-shift windows by ideal projected movement gives 149 new warnings among 7,891 quiet pairs below 2.5 units, 733 among 2,391 between 2.5 and 5, and 38 among 64 from 5 to below 10. Only one passage contributed to the last group. All other bins above five were empty. The two acquisition cohorts yielded 497 of 5,488 quiet pairs in the original 29 recordings and 423 of 4,858 in the additional 26. The cohorts differ in weather and view composition.

## Study limits and next comparison

The testbed needs a matched replay of the **same motion** from a substantially different bearing, with the same simulated report errors and a controlled apparent scale. That comparison would separate weak forward sensitivity from the limited viewing directions of this panel. For the rooftop trial, record the available range of viewing angles before choosing a claim about directional coverage. A ground track computed from the report under test is not independent truth.

## Reproduce

```powershell
python -B -S -m airwatch.paper_audit
python -B -m unittest airwatch.test_projection_geometry
python -B -m airwatch.projection_geometry_study Results/report-projection.sqlite Results/vectors.sqlite Results/frozen-pairs.sqlite Results/projection-geometry.sqlite Results/projection_geometry.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The first command checks public counts. The replay needs the three private parent archives, fresh destinations and a future UTC deadline. Local geometry records join to parent decisions by view, axis, shift and window index at the shared clock. Each reference window has 96 report schedules. The public file contains separate marginal tables for angle, range, local scale, ideal displacement, field of view, cohort and sky. Do not sum across partitions. Bounds prefixed by `arm_` apply to the entire signed displacement and repeat within each partition. Empty denominators have blank rates. Sparse groups have fewer than three passages, counted separately before and after matching.

A separate calculation using direct normalized coordinates reproduced 3,960 projections and 27,720 category assignments. All 168 marginal tables reconciled with the original warning and support counts across the two profiles and twelve signed shifts.
