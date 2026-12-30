# One track accounts for 188 of 189 calibrated false warnings

**The 188 Guarded false warnings with a proximity concern all came from a single recording.** Across the 96 simulated report schedules, those warnings involved 73 distinct camera exposures with a concern. Counting each window as an independent association failure would misrepresent the evidence.

[Motion protocol frozen before scoring](PROJECTION_MOTION_PLAN.md) · [All 528 groups](metrics/projection_motion.csv) · [Camera rule](../airwatch/projection_motion.py) · [Paired replay](../airwatch/projection_motion_study.py) · [Original cutoffs](PROJECTION_THRESHOLDS.md)

## What was visible before the reports arrived?

In the opening two seconds, the track in question moved just 2.20 px between representative observations 1.17 s apart. Its median detected width was 110.79 px. The exploratory rule required a displacement of at least 11.08 px in this case. It withheld this one weak-motion track. It also withheld two tracks with less than 0.5 s between representative times. All 15 unresolved Guarded ties stayed unresolved. This left 37 of the 55 recordings with an accepted track.

The rule uses only the opening [optical anchors](OPTICAL_PROVENANCE.md), image widths and exposure times. The evaluator later checks proximity to the simulated target. Being outside a tolerance can reflect a different track, an anchor offset or a registration problem. Neither identity nor the physical cause is established.

## Cost of abstaining

All comparisons below use the original shared timing correction and 15,840 scheduled windows per row. The columns count warnings. The cutoff is unchanged within each before–after pair. Every retained score and packet mask is identical to the original. The motion check cannot correct a wrong measurement or create a warning.

| Guarded comparison | Usable | Unshifted | +25 m forward | +25 m right | New forward warnings vs matched control | New right warnings |
|---|---:|---:|---:|---:|---:|---:|
| Fixed | 11,102 | 756 | 1,625 | 11,102 | 920 | 10,346 |
| Fixed with motion check | 10,350 | 553 | 1,421 | 10,350 | 918 | 9,797 |
| Other-seed cutoff | 11,102 | 189 | 190 | 2,954 | 1 | 2,765 |
| Other-seed cutoff with motion check | 10,350 | 1 | 2 | 2,764 | 1 | 2,763 |

The weak-motion track accounted for 190 usable windows, 189 fixed false warnings and 188 calibrated false warnings. The two shorter tracks accounted for 562 usable windows, 14 fixed false warnings and no calibrated false warnings. Removing them together reduced coverage from 70.1% to **65.3%**, below the earlier two-thirds criterion. The fixed false fraction among usable windows fell from 6.8% to 5.3%. For the other-seed cutoff, only one unshifted window warned, but the forward offset still produced only **one** new warning. A low false count alone does not make this a useful forward-displacement detector.

Under Silhouette, all 166 calibrated false warnings involved proximity concerns across five recordings, four passages, three aircraft seeds, four configurations and three skies. Withholding four weak-motion tracks reduced these warnings to one, with 10,179 usable windows remaining. Calibrated rightward warnings fell from 457 to ten, all ten still involving a concern. At the fixed threshold the false fraction fell from 15.7% to 7.3%. Results depend on which tracks and calibration examples remain.

## Interpretation for the paper

The screening result is exploratory on previously inspected data. A static camera may see little motion during a real head-on approach. A slowly moving foreground object may still pass. The original fixed and held-out comparisons remain the primary baseline. The [calibration sensitivity study](PROJECTION_REFIT.md) applied the same optical requirement to the other training aircraft. Leaving one recording out reduced the original Guarded cutoff by as much as 22.47 scaled image units.

## Reproduce

```powershell
python -B -m unittest airwatch.test_projection_motion
python -B -m airwatch.projection_motion_study Results/report-projection.sqlite Results/projection-thresholds-checked.sqlite Results/frozen-pairs.sqlite Results/original/manifest.json Results/expanded/manifest.json Results/projection-motion.sqlite Results/projection_motion.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Use a new output path and a future UTC deadline. Replay needs the original private detector traces, projection and threshold archives, and matched manifests. The local archive links each view to its prefix and treatment counts. Original exposure slots, packet masks and decisions remain in the hashed parent archives. The audit independently reconstructed all 110 prefix outcomes, 880 sets of unshifted exposures and the 528 public aggregate groups.

In the table, `original` and `motion` refer to the same windows before and after screening. `concerns` counts usable windows containing a participating out-of-tolerance or out-of-image target. `flagged` counts warnings among those windows. The recording, passage, seed, configuration and sky counts cover only these flagged warnings. `largest` gives the maximum such warning count for any one recording. `exposures` counts distinct recording–slot pairs with a concern contributing to unshifted warnings. It is blank for shifted arms. `gained` and `cleared` require identical packet masks against a usable control within each selection.
