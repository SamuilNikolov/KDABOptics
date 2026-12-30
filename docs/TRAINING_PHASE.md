# How much simulation motion was shared with detector development?

**All nine evaluation passages overlap the recorded Guarded 811 proposal training recipe.** At 1,090 of 1,179 evaluation times (92.5%), the same aircraft had a cached training example within 50 ms on the same simulated circuit. This is a material limitation on claims about unseen trajectories. It leaves the paired displacement experiment useful for studying how the score changes when the very same optical observations are compared with different reports.

## What was checked

The [audit plan](TRAINING_PHASE_PLAN.md) fixed the phase comparison before computing overlap. The [implementation](../airwatch/training_phase.py) read the recorded recipe for the proposal network, with seed 811, 18 epochs, five development conditions, two flight phases and five aircraft. The inventory contained 50 clips with 4,860 cached examples before augmentation. Each example was linked to the recorded capture time and simulation time through its source frame. No pixel decoding, detector outputs, radio positions or warning scores entered this audit.

The audit reconstructed the projected aircraft origin from each stored center-relative regression label and the projected airframe envelope. Its maximum disagreement with the current calibrated projection was approximately 0.0000035 pixels. This is a **label consistency check**. It says nothing about the error of a learned prediction. The cached width, pitch and roll also matched the reconstructed values at the stored precision. The audit verified all evaluation target coordinates against the same simulator.

We compared matching aircraft on a periodic circuit using scene time, taking the shorter time difference around the wrap. A sample belongs to an evaluation passage from the first instant up to, but excluding, its 16-second endpoint. Duplicate camera configurations and repeated skies count once per passage. At each of the 131 archived evaluation times from 1.5 through 14.5 s, the proximity check uses the nearest cached example of that aircraft anywhere on its circuit. We retained gaps even when the nearest exposure was several seconds away.

| Quantity | Observed |
|---|---:|
| Passages with at least one overlap | 9 / 9 |
| Configurations and recordings represented | 11 / 11 and 55 / 55 |
| Training clips with at least one overlapping example | 45 / 50 |
| Distinct cached examples inside evaluation intervals | 3,495 / 4,860 |
| Evaluation times within 50 ms | 1,090 / 1,179 |
| Evaluation times within 100 ms | 1,108 / 1,179 |
| Median and largest nearest gap | 15.816 ms and 5.155 s |

The [aggregate table](metrics/training_phase.csv) includes the empty nonoverlap group. The final two proximity counts were independently recomputed using signed time remainders for every candidate pair. These fractions describe motion repetition across a fixed schedule. They do not measure pixel duplication, recognition accuracy or a causal effect of training overlap.

## Consequences for validation

The current proposal file matches the Guarded proposal fingerprint recorded in the paired runs. The training recipe and cached labels establish what development data were available. They cannot prove the precise training lineage of those weights. The bundled detector and auxiliary networks require separate provenance checks. Withholding aircraft seeds during threshold calibration does not remove shared motion from detector training.

The [archive screen](TRAJECTORY_SPLIT.md) found no separate trajectory that qualifies for independent evaluation. A stronger test would freeze the detector and analysis first, then acquire new trajectories with distinct path geometry, timing and appearance. Keep each complete trajectory and all of its camera and weather variants on one side of the split. Audit the split before decoding evaluation tracks. If only disjoint segments of existing circuits are available, report them separately as an internal sensitivity check.

## Reproduction with local inputs

The audit requires the private proposal recipe, cached labels, recording metadata, meshes, circuit files and [vector archive](../airwatch/vector_study.py). Supply fresh destinations and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_training_phase
python -B -m airwatch.training_phase VECTORS.sqlite OUTPUT.sqlite SUMMARY.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The local database records source hashes, sample membership, matched nearest frames, all times in seconds and label errors in pixels. The public CSV contains only totals and summary statistics.
