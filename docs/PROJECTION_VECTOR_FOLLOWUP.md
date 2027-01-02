# How often did later observations resolve the lateral direction?

Eight seconds after the first warning, an updated fit gave the correct signs for both 25 m lateral shifts in **3,208 of 5,280 scheduled replays (60.76%)**. Among the 3,657 replays with an updated fit, the same count gives **87.72%**. The first fraction includes failures to acquire or retain observations. The second describes what the available updates showed.

[Exploratory plan and timing correction](PROJECTION_VECTOR_FOLLOWUP_PLAN.md) · [Frequencies](metrics/projection_vector_followup.csv) · [Public calculation](../airwatch/projection_vector_followup.py) · [Archive analysis](../airwatch/projection_vector_followup_study.py)

## Starting the clock at the warning

The [earlier comparison](PROJECTION_VECTOR_REVERSAL.md) followed 3,445 encounters known to have observations in all three windows. Here we retain all 5,280 histories from 55 simulated recordings of nine development passages. No rule for updating the fit uses future completeness.

We kept the Guarded optical track selected without the reported coordinates, the correction for age and the original matches. We fitted the horizontal displacement separately to each copy of the reports, using all pairs received through the cutoff. The evaluation required a positive component across the course on the rightward copy and a negative one on the leftward copy. The true course, imposed displacements and unshifted estimates entered only when scoring the fits.

The windows ended at 6, 10 and 14 s. For both displacements, 3,768 first warnings occurred at 6 s, 71 at 10 s and 1,441 replays never warned. The 71 have no observation 8 s after their first warning. A subsequent fit required at least one new pair in the preceding four seconds. It did not require a second warning. When no pair arrived we classified the estimate as held, even if it had been correct.

| Delay (s) | No warning | Past end | Held | No fit | Updated | Right | Left | Both | Both / scheduled (%) | Both / updated (%) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1,441 | 0 | 0 | 0 | 3,839 | 2,401 | 2,707 | 1,269 | 24.03 | 33.06 |
| 4 | 1,441 | 0 | 13 | 0 | 3,826 | 3,168 | 3,152 | 2,494 | 47.23 | 65.19 |
| 8 | 1,441 | 71 | 111 | 0 | 3,657 | 3,369 | 3,496 | 3,208 | 60.76 | 87.72 |

The five columns after delay partition the 5,280 replays. The initial fit counts as updated. Right and Left count correct signs within the updated fits, with overlap given by Both. All due fits had rank two. At 8 s the 3,445 complete encounters supplied 3,105 successes. The other 212 updated fits supplied 103. The additional observations thus changed both the sample and the fraction correct relative to the complete encounters alone.

## Direction changes and control warnings

For each delay, Initial counts successes at the first warning among the replays with an update at that delay. Gains and losses compare those same replays at the two times. Lost coverage counts initial successes that no longer have an update. Control counts updates for which the unshifted stream had warned at or before that cutoff. The final column gives the intersection of Control and Both.

| Delay (s) | Initial | Gains | Losses | Lost coverage | Both | Control | Control and both |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1,269 | 0 | 0 | 0 | 1,269 | 250 | 60 |
| 4 | 1,260 | 1,632 | 398 | 9 | 2,494 | 407 | 198 |
| 8 | 1,181 | 2,144 | 117 | 88 | 3,208 | 566 | 440 |

The gain over the full schedule at 8 s was $2{,}144-117-88=1{,}939$ successes. Of 586 histories with a control warning by that cutoff, 566 had updates and 20 had held estimates. Another 16 of the 602 histories with any control warning fell outside the recorded follow-up. Among updates without a control warning by then, both signs were correct in 2,768 of 3,091. These control comparisons require unshifted copies available only in the experiment.

## How much information did an update require?

The next table counts valid pairs in the latest window. Both counts successes for both shifts in the adjacent group. Including held values adds successes without a new observation. It never extrapolates beyond the recording.

| Delay (s) | Held | Both held | One pair | Both with one | Two or more | Both with two or more | Both including held |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 | 0 | 3,839 | 1,269 | 1,269 |
| 4 | 13 | 9 | 99 | 54 | 3,727 | 2,440 | 2,503 |
| 8 | 111 | 62 | 121 | 33 | 3,536 | 3,175 | 3,270 |

At 8 s, carrying the last values forward gives 3,270 successes (61.93% of scheduled replays). Requiring two new pairs gives 3,175 (60.13%). The 121 fits with exactly one new pair supplied 33 successes. A new pair can change an estimate even when the most recent window cannot independently issue a warning. A simulated update can still contain an old position or an exposure already in use.

We checked the two warning histories separately. As in [Table I](../paper/manuscript.pdf#page=6), the rightward displacement produced 11,102 warnings and the leftward displacement 11,074. In 28 histories only the rightward displacement warned in the second window. The first warning coincided in every history with a warning. Requiring a repeated warning would have excluded these 28 observations from the paired comparison at 4 s.

## Variation among passages

Both counts successes on updated estimates. The last column gives the change over 8 s in percentage points of each passage's scheduled replays. The two update counts can differ.

| Passage | Scheduled | Initial fits | Both at warning | Fits at 8 s | Both at 8 s | Change (points) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 480 | 96 | 33 | 93 | 90 | +11.88 |
| 2 | 480 | 192 | 37 | 170 | 88 | +10.62 |
| 3 | 480 | 288 | 101 | 285 | 255 | +32.08 |
| 4 | 480 | 288 | 68 | 288 | 261 | +40.21 |
| 5 | 480 | 288 | 101 | 282 | 264 | +33.96 |
| 6 | 480 | 288 | 70 | 285 | 224 | +32.08 |
| 7 | 480 | 479 | 177 | 384 | 357 | +37.50 |
| 8 | 960 | 960 | 333 | 920 | 873 | +56.25 |
| 9 | 960 | 960 | 349 | 950 | 796 | +46.56 |

The scheduled fraction increased on all nine passages. The pooled increase was 36.72 percentage points. Giving each passage equal weight gave 33.46 points. Leaving one passage out at a time gave pooled increases between 32.38 and 39.33 points. The ranges describe sensitivity to the sampled passages. Each recording contributed 96 histories, so the counts do not represent independent flights.

## Reproduction

Run `python -B -S -m airwatch.projection_vector_followup` and `python -B -S -m unittest airwatch.test_projection_vector_followup` from the repository root. The [checks](../airwatch/test_projection_vector_followup.py) reconcile all 355 aggregate rows against [earlier first signs](PROJECTION_VECTOR_SCHEDULE.md) and [time histories](PROJECTION_VECTOR_REVERSAL.md) on the complete sample. Row uses the same anonymous passage order. Control and left encode no pair (X), one pair (S), quiet (Q) or warning (W) in each window. The rightward stream warned in every Q or W window. Course gives the cumulative sign result at each window close, beginning with the first warning. B denotes both correct, R right only, L left only and U unavailable. A dash precedes a warning or indicates its absence. A window with no new pair after the warning repeats the preceding result.

With the original archives and NumPy, run `python -B -m airwatch.projection_vector_followup_study ARCHIVE_ROOT`. An independent solution of 11,446 unshifted fits by QR factorization reproduced the frequencies. The smallest distance of the absolute unshifted component from the 25 m boundary exceeded 2 mm. [Constructed examples](../airwatch/test_projection_vector_followup_study.py) test a changed estimate after a gap, rank loss and invariance to later reports.

The delays refer to scheduled receipts and exclude computation. The study does not measure processing latency, verify identity under competing tracks or show that an observer knows which signs are correct. Opposite shifts are separate trials. Their sign recovery neither measures the error in meters nor establishes the cause of a disagreement.
