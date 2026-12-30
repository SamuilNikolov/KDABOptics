# How much of the apparent displacement came from the optical measurement?

**On unshifted reports, replacing the measured image point removed all 188 apparent lateral discrepancies of at least 25 m.** These windows came from one recording. The median absolute distance in this subset fell from 57.76 to 1.48 m. Each image warning in the subset also cleared. Report errors and timing remained unchanged.

[Analysis plan](PROJECTION_DISPLAY_REFERENCE_PLAN.md) · [Paired results](metrics/projection_display_reference.csv) · [Calculation](../airwatch/projection_display_reference.py) · [Replay](../airwatch/projection_display_reference_study.py) · [Tests](../airwatch/test_projection_display_reference.py)

## Hold the original warning set fixed

We retained the Guarded optical track and the shared delay correction. For each contributing exposure we substituted the projection of the intended aircraft origin, interpolated from the simulated trajectory. We then recomputed both the image warning and the [signed distance](PROJECTION_BEARING.md) to the vertical plane through the observed bearing. The mask, report positions, times and selected exposures were identical. The substitution uses information unavailable to a live observer.

Of 15,840 scheduled unshifted windows, 11,102 supported both calculations. A quiet or warned decision is separate from the magnitude in meters. The table gives absolute distance from zero, in meters. Each row uses the same windows for both measurements.

| Windows selected | Count | Median measured | Median reference | 90th percentile measured | 90th percentile reference |
|---|---:|---:|---:|---:|---:|
| All usable | 11,102 | 1.67 | 1.59 | 4.22 | 3.94 |
| Original warning | 756 | 2.91 | 1.81 | 74.21 | 5.08 |
| Original warning and magnitude at least 25 m | 188 | 57.76 | 1.48 | 79.74 | 3.62 |
| Warning after substitution | 557 | 1.81 | 1.84 | 5.41 | 5.54 |

The first three rows preserve the original selection. The last row asks a different question. After substitution, 523 original warnings persisted and 34 new ones appeared. Comparing only the two sets of warnings would change the sample while changing the measurement.

Among the original 756 warnings, the mean absolute distance decreased by 13.64 m. Giving the nine passages equal weight reduced the decrease to 5.97 m. Omitting each passage in turn gave decreases of 0.001 to 6.748 m. The 188 large estimates do not represent independent tracking failures.

## Which warnings cleared?

A proximity flag indicates an observed anchor at least 8 pixels or half a detected box width from the reference, whichever is greater. The [anchor comparison](PROJECTION_ANCHORS.md) applied this diagnostic after scoring. It did not affect the optical track selection.

| Proximity flag | Original absolute distance | Usable | Original warnings | Reference warnings | Warned in both |
|---|---|---:|---:|---:|---:|
| No | Below 25 m | 10,912 | 567 | 557 | 523 |
| No | At least 25 m | 0 | 0 | 0 | 0 |
| Yes | Below 25 m | 2 | 1 | 0 | 0 |
| Yes | At least 25 m | 188 | 188 | 0 | 0 |

Every large estimate was flagged. No reference estimate reached 25 m. When reports were shifted 25 m to the left, the [same 188 windows](PROJECTION_DISPLAY.md) had the wrong sign. All 188 signs changed to the correct side after substitution. These findings isolate the effect of replacing the optical point. They do not identify the object the tracker followed or establish how a field recording would behave.

For a 25 m forward shift, none of the 920 [new warnings](PROJECTION_DISPLAY.md) on quiet controls reached 25 m of apparent lateral distance. The median absolute distance among these 920 fell only from 6.61 to 6.39 m. An along-track change can displace the reported position across the camera bearing even with exact image points.

The other tracker, Silhouette, produced 646 unshifted warning windows with magnitudes of at least 25 m across four passages. Substitution reduced all 646 below 25 m, but 93 still warned. The angular image test uses two coordinates, whereas the signed distance measures one component in meters.

## Reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_display_reference
python -B -m airwatch.projection_display_reference_study Results/report-projection.sqlite Results/projection-anchors.sqlite Results/projection-display.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/display-reference.sqlite Results/projection_display_reference.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

Replay requires the five matching private input archives, fresh output paths and a future UTC cutoff. The archive retains masks, flags, paired decisions and signed estimates by recording, reporting history and window. The public table covers two trackers, four timing conditions, controls and four horizontal shifts. Every selected window had both signed estimates. The sign counts refer only to lateral displacements. Large estimates use absolute distance from zero, while error summaries use the injected lateral component. Paired changes in mean absolute error are reference minus measured. Omission limits use the remaining contributing passages with equal weights. Empty estimates and undefined omission limits are blank.

An independent calculation interpolated the aircraft's horizontal position directly at the selected exposure using 30 Hz frame indices and 10 Hz trajectory knots. It computed signed distances from the sine of the azimuth difference without projecting the reference into the image. It also checked the archived decisions, proximity flags, 633,600 scheduled windows and 8,192 numerical fields in 256 aggregate rows.
