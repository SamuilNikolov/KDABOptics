# Protocol for an image-only motion check

The [calibrated single-camera replay](PROJECTION_THRESHOLDS.md) showed that 188 of 189 unshifted Guarded alerts involved an anchor far from the intended projected point or a point outside the image. Those are repeated windows. Are they concentrated in a small number of tracks? Can a weak motion requirement abstain on some of them without sacrificing a large share of usable windows?

This exploratory plan follows inspection of the warning totals. The optical rule below is fixed before scoring the motion check. It cannot retroactively validate a new detector on independent data.

## One candidate rule

Keep the original two-second camera A selection exactly. For a selected track, sort its prefix detections by exposure. Fit a straight line through the median position and median time of the first and last thirds, taking the floor of one third of the count at each end. Use the measured lower anchors, with componentwise medians in pixels. Measure the Euclidean separation of the two representative positions and the median Euclidean residual of all prefix points from this line at their own exposure times.

Require at least half a second between representative times and separation of at least the largest of 4 px, one tenth of the median detected width and three times the median residual. This tests whether apparent motion is discernible above jitter in a fixed camera. It can reject legitimate nearly radial or slow motion. No threshold search, alternate selection or reacquisition. Missing, short and tied prefixes remain unresolved. Never use a report, simulator trajectory, model label, second camera or post-prefix measurement in the check.

## Paired audit

* Use the original threshold archive without retraining. Preserve each 1 Hz draw, packet mask, score, cutoff, comparison outcome and retrospective proximity flag. A rejected track removes support for the recording in every arm. On retained windows the scores and masks must remain identical. Never treat withholding as a clean decision.
* Primary comparison uses Guarded with shared timing, unshifted, +25 m forward and +25 m rightward, at both original thresholds. Include the other profile, clock conditions and signed levels as secondary comparisons. Report usable windows and warnings before and after the check, warnings involving a concern, retained and excluded counts, and changed warning yield on the same reports as the nominal control.
* Count how many distinct recordings, configurations, skies, passages and aircraft seeds contribute warnings involving a concern. Report the largest recording contribution. For unshifted data also count unique contributing image exposures across the repeated draws. No inference of identity error from anchor distance alone.
* Preserve source links and diagnostics locally. Report aggregate groups only. A reduction in raw alerts is unsurprising when observations are withheld. Compare the false fraction among usable windows and the response relative to **all scheduled** windows. Keep the primary results unchanged.
