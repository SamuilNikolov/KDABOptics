# What the optical comparison measures

**The anchor is a learned estimate of the projected simulator position.** It is a two-dimensional point, separate from the center of the image box. Its physical correspondence on a real aircraft has yet to be established.

## Clarification of the frozen plans · 30 December 2026

The [projection](PROJECTION_PLAN.md) and [motion](PROJECTION_MOTION_PLAN.md) plans called this a “lower” anchor. The field used in both studies was `anchor_px`. The point can lie above or below the box center. No bottom edge, landing gear, antenna or other visible landmark was explicitly selected. This clarification changes no stored measurements, pairings, decisions or thresholds.

1. For offline supervision, [evaluation_labels](../airwatch/recordings.py) projects the aircraft position from the simulator state through the calibrated lens. It separately projects the airframe envelope to calculate its image center. The [original](../airwatch/collect.py) and [weather](../airwatch/weather_data.py) training paths encode the offset to the projected position. The [weather training code](../airwatch/weather_train.py) applies crop, scale and rotation perturbations to this target. The [training motion audit](TRAINING_PHASE.md) checks the stored proposal labels against this definition. It does not certify the lineage of an exported network.
2. At inference, [Sweep](../airwatch/images.py) converts each image to grayscale and measures change relative to earlier exposures. The detector scores 96 × 56 two-channel patches. The [decoder](../airwatch/infer.py) estimates two separate offsets from the candidate position. It scales the center outputs by one eighth of the candidate width and the anchor outputs by one sixth. The tracker assigns candidates by predicted image position and size. The standard assignment expires tracks after a gap of at least 350 ms and requires three observations before output.
3. [describe](../airwatch/geometry.py) fits a straight line to each coordinate of the tracked anchors from the preceding 220 ms including the current frame. The first fit supplies residuals for one reweighted fit. The intercept at the most recent exposure is the reported anchor. The center comes from the latest box. Consecutive anchors share image history. Treating every frame as an independent trial would overstate the evidence.
4. [Guarded 811](../airwatch/reserve_protocol.py) uses a longer motion baseline after warmup, a foreground proposal model, image rechecks for unmatched tracks, two mask and outline branches, and additional conditions on type release. [Silhouette](../airwatch/run.py) uses the basic search and the bundled mask and outline branch. Guarded and Silhouette differ at multiple stages. A difference in warnings cannot be assigned solely to classification. The [projection rule](../airwatch/report_projection.py) can use a track with a withheld type.

## Independence and reproducibility

In the original paired runs the two cameras had separate recognition state. Their common input schedule depended on both raw frame indexes. A registration failure in camera B did not by itself remove a camera A observation. The [standalone replay](SINGLE_SCHEDULE.md) follows the [frozen plan](OPTICAL_PROVENANCE_PLAN.md) and replays only the first camera through a fresh [recognizer](../airwatch/tower.py) for each recording and profile. It supplies sensor dimensions, the camera A lens, a settled flag, exposure time and camera A pixels. Neither a flight plan nor an ADS-B report is supplied to the recognizer. The experimenter still selected camera aim, simulated passages and conditions, and used simulator state to generate labels and reports. The timing correction in the primary study assumes simulated reference traffic.

The [original fingerprint](../airwatch/paired_models.py) records the primary bundled detector, five Guarded network files, selected implementation modules and library versions. It omits the bundled mask and outline weights and some imported code. The new check also hashes additional local modules, including geometry and shape processing. It cannot retroactively establish every original dependency. Interpret a matching replay as output agreement on these particular inputs. It cannot establish independent training and evaluation, robustness to novel flights or field performance.

To repeat the check with the private recordings, supply the two acquisition roots followed by the two paired-output roots and a fresh directory. Set a future UTC deadline. The script stops at a STOP file in the output directory, its parent or an explicit stop directory. An interrupted run can reuse verified checkpoints when the manifests match.

```powershell
python -B -m unittest airwatch.test_single_replay airwatch.test_paired_models
python -B -m airwatch.single_replay ORIGINAL_IMAGES EXTRA_IMAGES ORIGINAL_PAIRS EXTRA_PAIRS OUTPUT --until YYYY-MM-DDTHH:MM:SS+00:00
```

Checkpoints include empty frames. An exact match requires the same ordered rows of track identifiers, model calls, centers, anchors and box dimensions. The comparison also counts added and removed tracks, changes of type on shared identifiers and the maximum absolute difference in pixels over shared rows. The completion record verifies archive integrity. It does not force the comparisons to agree.
