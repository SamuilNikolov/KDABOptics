# Why did partially observed encounters warn more often?

**One recording accounted for 94 of the 128 unshifted warnings on partial replays.** Using the simulated aircraft origin at the same exposures removed all 94. The recording had only two complete replays, both of which also warned. These 96 observations represent repeated use of one image sequence.

[Analysis plan](PROJECTION_COMPLETENESS_PLAN.md) · [Results](metrics/projection_completeness.csv) · [Calculation](../airwatch/projection_completeness.py) · [Replay](../airwatch/projection_completeness_study.py) · [Tests](../airwatch/test_projection_completeness.py)

## What changes with the image point?

Each [encounter replay](PROJECTION_ENCOUNTER.md) combines one recording with a history of 12 scheduled receipts. We counted a warning if any of the three disjoint four-receipt blocks warned. The primary comparison uses Guarded, shared timing, no displacement and the original threshold of five. We replaced the measured point with the [simulated aircraft origin](PROJECTION_ANCHORS.md) only after optical selection. Each pair of decisions uses identical exposures and reports.

| Usable blocks | Replays | Measured warnings | Removed | Introduced | Reference warnings |
|---|---:|---:|---:|---:|---:|
| All three | 3,445 | 474 (13.76%) | 32 | 31 | 473 (13.73%) |
| One or two | 394 | 128 (32.49%) | 103 | 0 | 25 (6.35%) |
| None | 1,441 | — | — | — | — |

The measured warning fraction was 18.73 percentage points higher on partial replays. With reference points it was 7.38 points lower. Complete replays had more opportunities to warn. They also came disproportionately from other recordings.

For the recording with 94 partial warnings, every replay included a measured point at least 8 pixels or half a box width from the simulated origin, whichever distance was greater. This was the only recording with such points on usable blocks. The [proximity check](PROJECTION_ANCHORS.md) uses simulation truth. It neither established an identity error nor entered the detector. We retained the recording. Omitting it as a sensitivity check left 34 warnings on 300 partial replays (11.33%) and 472 on 3,443 complete replays (13.71%).

## Matching the recording mix

Among the 39 recordings with both partial and complete replays, the partial fraction was higher in 13, equal in nine and lower in 17. Giving these recordings equal weight, the mean within-recording difference was **−0.97 percentage points**. With reference points the mean difference was −3.93 points. One other recording contributed partial observations only. Fifteen had no usable block.

| Group omitted, one at a time | Pooled difference, measured (pp) | Pooled difference, reference (pp) |
|---|---:|---:|
| Recording (55) | −2.38 to 28.38 | −7.71 to −5.40 |
| Passage (9) | −2.51 to 31.51 | −11.53 to −5.41 |
| Aircraft seed (5) | 3.20 to 22.59 | −19.60 to −1.39 |

Each difference is partial minus complete. Omission changes the composition of both groups. The ranges measure sensitivity to that composition. They are not confidence intervals. None of these comparisons estimates the effect of deleting an observation at random.

## What was missing?

The [support audit](PROJECTION_SUPPORT.md) assigns each unavailable block to the first step leaving fewer than two possible pairs. A history is mixed when its missing blocks failed at different steps. Several mechanisms may act within a block.

| Failed step on partial replays | Replays | Measured warnings | Reference warnings |
|---|---:|---:|---:|
| Packet retention | 197 | 34 | 24 |
| Exposure availability | 7 | 0 | 0 |
| Selected track present in time | 181 | 90 | 1 |
| Mixed | 9 | 4 | 0 |

Of the 94 partial warnings on the single recording, 88 belonged to the selected-track group, four to the mixed group and two to packet retention. An absent track in one block and a distant measured point in another can occur together. In 1,440 wholly unobserved replays the initial optical selection ended in a tie. The remaining wholly unobserved replay had different failures across its blocks.

For [rooftop evaluation](ROOFTOP_VALIDATION.md), report the distribution of observable blocks per encounter and preserve the independently reviewed association and recording group. A pooled warning fraction can hide which encounters supplied the evidence. These simulated fractions give no field false-alarm probability.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_completeness
python -B -m airwatch.projection_completeness_study Results/encounters.sqlite Results/anchors.sqlite Results/projection-support.sqlite Results/completeness.sqlite Results/projection_completeness.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Replay requires three private archives sharing a single original projection archive and fresh output paths. The local controls table preserves the masks, block stages, measured and reference codes and proximity flags, ordered by recording and report history. The largest contributor and its overlap with the proximity flags were checked on those private rows. The public file contains no recording identifiers.

For each profile and clock, use the three rows with `stage=all` as totals. The other rows partition partial and empty histories. A flag concerns any contributing point in a usable block. Fields beginning with `blocks_` count windows. The remaining counts concern replays or their groups. The `partial,all` row carries the percentage point differences and omission results. A blank rate has no denominator or does not apply. Independent verification recomputed all 126,720 block records and all 11,040 fields in 184 aggregate rows, including undefined results.
