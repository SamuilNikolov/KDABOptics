# Verify the provenance of the single-camera observations

The primary [projection study](PROJECTION_PLAN.md) selected camera A detections from a paired replay. Reading one view from a stored pair is weaker evidence of optical independence than reproducing those detections with only that camera's pixels. This check is a software and provenance audit on the original recordings. It cannot provide a new independent test set.

## Confirm data flow before changing the schedule

1. Check both recording cohorts against the two paired replay manifests, current pipeline fingerprints and original camera/trace digests. Verify that the paired slot list is the intersection of the two raw capture indexes. Count slots missing from A, missing from B and uniquely available in A.
2. Instantiate a new recognizer for each camera A recording and profile. At inference supply only its fixed calibration, exposure time and current decoded camera A frame, using the original common slots. Do not initialize a second detector or pass any camera B detections, registration results, group track, aircraft state, ADS-B value or cached output into inference. Read the stored detection outputs for comparison only after computing the new trace.
3. Compare every frame's track identifiers, model calls, center, anchor, width and height with the stored view. Report exact equality and maximum coordinate differences on common track identifiers. A tolerance must not silently turn a mismatch into an exact result. Compare the two-second lock and the stored post-lock observations with the primary archive. Preserve differences and incomplete runs locally.
4. Trace preprocessing, temporal dependence, control parameters and training provenance. Distinguish files actually covered by the original fingerprints from unrecorded dependencies. Do not infer independence from training data merely because evaluation inputs were processed separately.

## Check the common-slot restriction separately

After the original-schedule check, replay all available A frames for recordings where A had additional exposures. Reuse an identical computed trace when there is no change in exposure membership. Compare the two-second lock, observations and fixed-threshold shared-clock results with the paired schedule. Preserve associations, missing comparisons and exact report masks for each scenario. Report any changed coverage, unshifted warnings and ±25 m directional warnings on common and distinct support. Do not replace the original primary result.

Keep the regenerated traces and file identities private. Any published numbers are software replay checks conditional on matching source recordings, model versions and runtime. Repeated detector outputs are not new observations.
