# Do the same replays account for the three counts of 96?

In the [first-warning analysis](PROJECTION_VECTOR_ELLIPSE.md), one simulated passage supplied 96 control ellipses excluding the origin, 96 negative forward intervals and 96 negative rightward intervals. The passage had 480 replays. The three totals could describe identical, overlapping or disjoint sets. We chose the question after seeing the passage margins. The following comparison is exploratory and uses the existing development recordings.

## Match the observations before substituting the image point

Keep the original Guarded optical choice, exposure slots, shared age estimate, scheduled receipt times, loss masks, position errors and report membership. Retain the unshifted control and separate constant 25 m forward and rightward shifts. Use the primary correlated ellipse at the original first warning in each stream. Reproduce the [125 decision cells](metrics/projection_vector_ellipse.csv) and [nine passage totals](metrics/projection_vector_ellipse_groups.csv) before interpreting the comparison.

For each of 5,280 recording and history pairs define three events in order.

1. The control warns and its ellipse excludes zero displacement.
2. The forward replay warns and the whole projected interval lies below zero along the forward shift.
3. The rightward replay warns and the whole projected interval lies below zero along the rightward shift.

Tabulate all eight combinations in the passage with 96 events of each kind and in the remaining eight passages together. Absence of an event includes no warning. Retain the original warning and coverage denominators separately. Within the triple intersection count how often all three warning times agree. Count contributing recordings and distinct report histories within a passage. Report the largest number of triple events from one recording. The same history reused in another scene contributes a second replay.

## Compare bearings at the original decision

Use the [simulated aircraft origin](PROJECTION_ANCHORS.md) projected at the very same exposure, as in the [bearing comparison](PROJECTION_VECTOR_LIMITS.md). Recompute the horizontal normals, signed distances, estimate and covariance from this substitute point. Preserve every valid pair through the original stream's first warning, including earlier isolated observations. The change in bearing can change the uncertainty as well as the estimate. The reported position must never select the track or the exposure.

At the original cutoff evaluate both the original and substitute fits, whether or not the substitute point still gives a warning. Retain singular fits explicitly. Check separately whether the **same four-receipt block** would still warn under substitution. No search for an earlier or later substitute warning enters this comparison.

For each stream publish paired counts of the original and substitute classifications and same-block warning status. Separate the selected passage from the remainder. Show gains as well as losses of origin exclusions in controls and of strictly positive and strictly negative intervals in displaced replays. For triple events report how often all three original classifications persist, how often none persist, and how often the control warning clears. Keep any missing fit separate from a cleared outcome. Present results on all original warnings as well as on the selected events.

## Checks and limits

* Read existing archives one view at a time. Check source hashes, view membership, exposure slots, report masks and measured bearings. Check the original and substitute warning decisions against the stored residuals where available.
* Verify that the substitute estimate translates by the imposed vector relative to the substitute control on the same prefix. Check a constructed example with a changed bearing and an unchanged time, a loss before the cutoff, a rank failure and a later observation that cannot affect the result.
* Publish only aggregate frequencies, with no view or history keys. Retain the link to the original passage margins and test public reconstruction independently of the archives.
* The substitute point is available only in the simulation. A change under substitution measures sensitivity to the image point, which may reflect localization, reference-point choice or association. It cannot establish the cause. The substitution preserves the original warning selection. It cannot estimate a warning rate for a monitor operating with different observations.
