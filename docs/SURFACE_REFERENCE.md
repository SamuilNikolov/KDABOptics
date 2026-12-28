# Checking the ground reference before reporting clearance

A long green boundary can switch from one side of a taxiway to another. A line fit alone does not tell us which edge we found. On the [real touchdown sequence](FLARE_RULER.md) the new check **rejected the suspect late reference before calculating heights**. At the original reference, it retained 19 of 32 approach frames. The descent estimate was 1.14 m/s and the fitted crossing was 50 ms before the visible smoke mark.

[Real replay](metrics/surface_field.csv) · [Synthetic targets](metrics/surface_trials.csv) · [Reference check](../airwatch/surface_reference.py) · [Test harness](../airwatch/surface_trials.py)

## Two features in a side view

Under the green edge there is a long dark band on the runway. The method does not need to identify its material. The check uses frames with two visible main wheels.

1. Follow the fitted slope of the grass boundary. Take the median intensity across the central 912 columns at each row offset below it. A small part of the aircraft has little influence on this profile.
2. Accept a single local intensity minimum at least 12 grayscale levels below both shoulders ten pixels away. Distinct candidates over six pixels apart cause an abstention. Center the band by local intensity deficit. Very short profiles cannot pass.
3. Convert the separation to an apparent vertical distance using the same wheel scale as the [earlier ruler](FLARE_RULER.md). This is a projected separation, **not a surveyed ground distance**. Require eight or more available approach checks and at least five on the rollout. Reject a change in their medians above 0.075 m or a median absolute deviation over 0.05 m in either interval.
4. Exclude individual observations over 0.12 m from the approach median or missing either feature. Refit the grounded zero and descent from the surviving observations. No height is released when the sequence fails.

This is retrospective. A later ground segment and an approximate aspect schedule are required. The cutoffs are development choices informed by the original frames. The additional feature shares the camera and scale with the first. Agreement is useful evidence of consistency and does not prove a physical identity.

## What happened on the real recording

The fixed detector on the original recording gave the following results. Approach and rollout windows were selected manually. Each test uses the same 32 approach frames. The mixed reference combines three earlier and four late rollout frames.

| Reference | Band checks on rollout | Change in apparent gap | Heights released | Crossing relative to smoke |
|---|---:|---:|---:|---:|
| Original | 6 / 7 | −0.034 m | 19 | −50 ms |
| Five frames later | 7 / 7 | −0.028 m | 19 | −31 ms |
| Beyond the apparent edge change | 13 / 13 | +0.533 m | 0 | Withheld |
| Mixed | 7 / 7 | +0.574 m | 0 | Withheld |

Previously the late interval supplied 21 raw height values before a later timing check rejected the descent. The new decision rejects the reference even though **all 13** later images pass the feature visibility check. At the earlier comparison frame, clearance remained about 0.62 m on the original reference and 0.64 m using the shifted reference. Neither value is externally verified. Smoke can lag contact and these results do not establish camera UTC or pressure altitude.

On the original reference the adaptive detector released nine heights and estimated 1.34 m/s of descent. On artificial dim, haze and streak transformations it returned 8, 13 and 14 heights, respectively. Its zero estimates ranged from 33 ms before to 32 ms after smoke across these four treatments. The warm ramp failed. Filtering can change which ground samples determine zero, so a new fit can have more heights than the original raw count. These transformations reuse a single video. They are not field weather validation.

## Known-truth tests

The simulator adds an independently projected dark band on the ground to the [existing tire target](../airwatch/flare_trials.py). Each condition uses the same 16 new random draws, each with 20 approach opportunities and nine later grounded images. The detector sees only the strips, approximate aspect, physical track and chosen windows. Truth enters the score after fitting. The artificial imagery simplifies tires, lighting, occlusion and pavement structure.

| Condition | Original fits / 16 | Checked fits / 16 | Heights released / 320 | Median absolute crossing error on released fits |
|---|---:|---:|---:|---:|
| Clear, constant focal length | 16 | 16 | 320 | 3.3 ms |
| Changing focal length | 16 | 16 | 320 | 4.7 ms |
| Added rain streaks | 16 | 16 | 305 | 7.5 ms |
| Glare ramp | 16 | 16 | 320 | 5.5 ms |
| Intermittent obstruction | 16 | 16 | 208 | 4.7 ms |
| Bright paint ends | 16 | 16 | 320 | 5.9 ms |
| Missing, disappearing or competing bands (each) | 16 | 0 | 0 | — |
| Green edge moves 7 m | 16 | 1 | 20 | 87.7 ms |
| Green edge moves 44 m | 0 | 0 | 0 | — |
| Both references move by similar apparent amounts, small shift | 16 | 16 | 320 | 84.1 ms |

The old fit already rejected the 44 m edge change through its time rule, but only after producing 320 raw gaps with errors above 20 cm. The extra feature vetoed the edge change first. The new check also removed every fit in clips with no usable secondary band, including otherwise good flights. For a 7 m shift, the thresholds 0.05, 0.075, 0.10 and 0.15 m let 0, 1, 11 and 16 sequences pass. Tightening that limit could not expose the smaller **joint** change. All 16 still passed at 0.05 m. An independent surveyed anchor is needed to distinguish that case.

The [third-feature experiment](STRIPE_REFERENCE.md) caught all 12 small joint shifts on a new set of synthetic passes when the stripe stayed fixed. It withheld all real estimates because it could not establish the same feature on approach and rollout.

## Reproduction

```powershell
python -B airwatch/check_surface_reference.py
python -B -m unittest airwatch.test_surface_reference airwatch.test_flare_ruler
python -B -m airwatch.surface_trials Results/pavement.csv --start 92 --runs 16
```

The public checker uses the standard library. To replay an equivalent private sequence, call `surface_trials.field` with indexed 960-pixel BGR strips, presentation times, aspect values, main-gear track, approach indices, a dictionary of rollout windows and a visual smoke time used only for scoring. The aggregate file excludes original images, per-frame coordinates and event timestamps.
