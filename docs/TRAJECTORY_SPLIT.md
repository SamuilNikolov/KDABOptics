# Can we reserve a new test set from the existing recordings?

**None of the screened recordings establishes a flight trajectory independent of detector development.** We found 28 additional recordings with the right sensor and a complete 30 Hz timeline. All depict one of two simulated light twins. Mapping their times to the default circuits places all 28 within motion already present in the proposal training cache. The recordings remain useful for testing variations in appearance.

## Accounting for exclusions

We followed the [inventory plan](TRAJECTORY_SPLIT_PLAN.md) using the camera and exposure metadata, before considering detector performance. The unit is a trial directory. Copies and repeated views need not represent distinct passes. The exclusions below are ordered, so each directory appears once.

| First exclusion | Trial directories |
|---|---:|
| Missing video or required metadata | 153 |
| Listed in the proposal training recipe | 50 |
| No parent acquisition request | 16 |
| Offline acquisition unverified | 744 |
| Incompatible camera | 36 |
| Exposure sequence off the 30 Hz grid | 50 |
| Sensor and timing accepted, separate trajectory unverified | 28 |
| **Total** | **1,077** |

The [full table](metrics/trajectory_split_checked.csv) also includes zero-count exclusions. An unverified offline flag leaves the acquisition mode unknown. We did not open the videos to judge image quality or assume a recording lacking that flag came from real traffic. The separate 55-recording paired panel had already been used for development and [all its passages overlap the cached training motion](TRAINING_PHASE.md). Copies prepared for inference timing do not count as extra trajectories.

For the 78 trials that reached the timing check, we linked the film frame indexes to the source exposure timestamps. We counted a repeated sensor frame only once. The 28 accepted timelines each contained 480 distinct exposures over 16 seconds, with 14 recordings per twin. Five of those timelines have a timestamp exactly at the excluded right endpoint. A first pass misclassified them because of floating-point addition. We corrected the boundary comparison and independently checked all 78 timelines with decimal timestamps.

The trial records contain aircraft names and scene times. They cannot establish an independent 3D flight path. We reconstructed the possible overlap under the default periodic replay, retaining the candidate-to-cache links locally. Every accepted timeline overlaps at least 414 cached exposures of the same aircraft under this assumption. Neither different camera appearance nor timing consistency proves independence. We have no evidence here of duplicate video frames across the training and candidate files.

## Next evaluation

A [separate engineering pilot](NEW_FLIGHT_PILOT.md) has since verified the new acquisition path. Keep the existing panel for paired perturbation experiments. For a test on unseen motion, reserve entire new trajectories before rendering. Start with fixed-camera airborne passes where new paths can be specified and checked independently of ground contact. Include substantially different viewing angles and lateral and vertical motion. Freeze the model files, thresholds, simulated reports and inclusion rules. Save realized pose and exposure timing separately from recognition inputs. Retain missing frames and withheld detections in the availability accounting. Report any engineering pilot separately and keep the final trajectories out of tuning.

## Reproduction

The [screen](../airwatch/trajectory_split.py) needs the local trial tree, checked proposal phase archive and primary projection database. Use fresh destinations and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_trajectory_split
python -B -m airwatch.trajectory_split PHASE.sqlite PROJECTION.sqlite OUTPUT.sqlite SUMMARY.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The local output retains names, metadata hashes, video sizes, timing counts, exclusions and phase matches. Only aggregate exclusions are published. The inventory covers the named simulation collections. It makes no claim about footage outside them or whether retraining under a different split could yield a valid new experiment.
