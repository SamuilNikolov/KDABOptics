# Which eye supplies the aircraft label?

**The two views contributed very different evidence.** At the primary 660 scheduled checks, Guarded returned 438 supported stereo positions. On those same positions the fixed camera alone supplied 293 correct labels and four wrong labels. The registered second camera supplied 185 correct and 77 wrong. Requiring agreement at the same instant produced 153 correct labels and zero errors at those scheduled times, but a denser replay exposed 13 errors.

[All 576 summaries](metrics/view_votes.csv) · [Optical release rules](../airwatch/view_votes.py) · [Weather design](WEATHER_LAYOUT.md) · [Label age study](VOTE_PERSISTENCE.md)

## All 10 Hz samples

The table uses Guarded on 55 registered recordings from nine simulated passages. Both cameras are required for the original position and track association. These label comparisons keep that common position and identity selection. Of 7,205 scheduled samples, **4,542** have optical support and 2,663 lack it. Each row sums to 4,542 across correct, wrong and abstained. Diamond swaps are included in wrong.

| Release rule | Correct | Wrong | Abstained | DA42 and DA62 swaps |
|---|---:|---:|---:|---:|
| One distinct current vote, original | 2,839 | 297 | 1,406 | 153 |
| A vote only | 3,048 | 55 | 1,439 | 12 |
| B vote only | 1,970 | 820 | 1,752 | 455 |
| Both now agree | 1,614 | 13 | 2,915 | 2 |
| Repeat within 700 ms | 2,772 | 273 | 1,497 | 146 |
| Other view within 700 ms | 1,721 | 38 | 2,783 | 10 |
| Other view at least 5° away | 1,557 | 38 | 2,947 | 10 |
| Other view at least 10° away | 875 | 38 | 3,629 | 10 |
| Same eye with changed aspect | 113 | 16 | 4,413 | 0 |

The two cameras cast votes together at 2,192 samples. At 565 of those they disagreed. The original rule withholds conflicting labels and accepts a single vote when the other eye is silent. The denser study uses correlated samples from the same recordings. A long run of mistakes can dominate the frame count.

## Why a simple preference for camera A is risky

At the 488 supported backlit Diamond samples, A produced **no correct calls**, 12 wrong ones and 476 abstentions. Camera B produced 233 correct calls but also swapped the Diamond types 138 times. The original rule made 148 swaps across all four backlit Diamond passages. Repeating a vote reduced that count to 142 while retaining 230 correct calls. Requiring both views now reduced it to two by withholding 486 labels and issuing zero correct ones. The stricter rule cannot be called a solution to this failure.

A stays fixed. B differs in physical viewpoint, field of view, image crop and the motion and registration procedure. Holding the stereo track fixed cannot identify which difference caused the asymmetry. No policy was selected for deployment. The next [camera controls](FIXED_CONTROLS.md) keep the same recordings while changing the treatment of B.

## Causal rules and scoring

- Read each eye's observed class from the archived correspondence at the designated track and epoch. Recompute the optical lock independently of the target label. Require exact agreement with the stored group vote and position availability before scoring.
- Single-eye and simultaneous rules use only current evidence. Temporal rules also require a current vote. They clear history on a missing position and reject any conflicting label in the last 700 ms. No policy carries a past label onto an empty observation.
- The repeat rule requires a prior tick. The other-view rule accepts evidence from the opposite camera at the same tick or earlier. The angle variants use the shortest difference in observer bearing relative to estimated ground course. The same-eye change rule requires at least 200 ms and one degree of change. Course is a noisy proxy for aircraft orientation. With horizontal speed below 8 m/s the angle is withheld.
- Use the simulator only for support and correctness after the optical decisions. Score every 100 ms from 1.5 to 14.5 seconds and separately at whole seconds 3–14. Neither schedule increases the number of independent passages.

## Reproduction

Use the [original and new matched databases](WEATHER_LAYOUT.md#matched-comparison-protocol) and the corresponding replay directories. The scorer checks each file digest, source campaign, detector profile and camera assignment. SQLite version 2 keeps per-eye votes and angles, source pairing, configuration, seeds, software and model provenance, decision reasons, witness camera, age and angular separation. Use the database digest, cohort, take and tick as the observation key. Group by aircraft and start time for passage-level analysis.

```powershell
python -B -m airwatch.view_votes Results/grid.sqlite Results/paired.sqlite Results/MatchedModels Results/weather.sqlite Results/WeatherModels Results/votes_by_view.sqlite Results/view_votes.csv
python -B -m airwatch.check_view_votes
python -B -m unittest airwatch.test_view_votes
```

The public checks reconcile the single-camera vote identities, nested angle thresholds, errors and abstentions, and the original 12-point weather counts for both profiles. Conditional type and weather groups overlap the totals.
