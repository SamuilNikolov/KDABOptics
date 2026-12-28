# Does holding a recognition label help?

**It can turn a brief mistake into a sustained one.** On the selected real recording, carrying the most recent family vote for up to 1.5 seconds increased correct outputs from 109 to 248 of 449 sampled frames. It also turned five wrong outputs into 49, including 34 consecutive wrong labels. Requiring four matching votes looked promising on this one clip but did not generalize to the KDAB testbed.

[All release counts](metrics/vote_persistence.csv) · [Causal replay](../airwatch/vote_persistence.py) · [Original field outputs](ANALYSIS_DATA.md#what-the-measurements-show) · [Matched testbed profiles](PAIRED_MODELS.md)

## The experiment

The rule receives only time, whether an optical state was returned, and a classifier vote on one previously selected track. It uses no flight data or truth label. It clears its history on a missing optical state, a gap over 160 ms or an explicit `other` vote. A different class clears prior votes and starts a fresh candidate. A null vote with a visible target can preserve earlier evidence until it expires. A new identity must always start a new stream.

Each testbed model supplies 29 recorded series of 131 query times spaced 100 ms apart. The simulation compares an exact type with the target type. The field trial uses 449 selected frames of one aircraft spaced about 102 ms apart, with A320 family as the reference. The field and testbed recognition problems differ. The field input has one selected target throughout. Frame times are clip-relative, so camera UTC is irrelevant to this **label-only** experiment.

| Policy | Rule |
|---|---|
| `instant` | Use the current vote only. |
| `last300`, `last700`, `last1500` | Hold the latest vote up to 300, 700 or 1,500 ms. |
| `two300` | Require two matching votes in 600 ms and a latest vote at most 300 ms old. |
| `four300`, `four700` | Require four matching votes in one second and a latest vote at most 300 or 700 ms old. |
| `archived` | Use the recorded field display as a comparison. Its internal evidence ages are unknown. |

## Correct, wrong and withheld

Each cell lists correct / wrong / withheld over the full schedule. An unavailable optical state counts toward withheld. The implementation also records any releases on states that fail the association audit separately. There were none in this dataset. **Every column contains repeated observations**. The field result does not estimate performance on additional aircraft.

| Policy | KDAB Guarded / 3,799 | KDAB Silhouette / 3,799 | Single real approach / 449 |
|---|---:|---:|---:|
| Immediate | 1,530 / 204 / 2,065 | 512 / 47 / 3,240 | 109 / 5 / 335 |
| Hold 300 ms | 1,575 / 239 / 1,985 | 576 / 70 / 3,153 | 176 / 14 / 259 |
| Hold 700 ms | 1,611 / 250 / 1,938 | 610 / 83 / 3,106 | 221 / 27 / 201 |
| Hold 1,500 ms | 1,648 / 252 / 1,899 | 656 / 87 / 3,056 | 248 / 49 / 152 |
| Four votes, 300 ms | 1,488 / 211 / 2,100 | 508 / 49 / 3,242 | 136 / 0 / 313 |
| Four votes, 700 ms | 1,521 / 218 / 2,060 | 533 / 58 / 3,208 | 152 / 0 / 297 |
| Recorded display | — | — | 237 / 16 / 196 |

The four-vote, 700 ms policy gained 73 correct Guarded outputs but removed 82 that were previously correct. It removed 25 errors and introduced another 39. The number of affected recordings fell from six to three while the total wrong count rose from 204 to 218. Frame-level and recording-level conclusions differ. A systematic confusion can survive a majority of successive votes because neighboring views are similar.

With the 1.5 s hold the longest wrong Guarded run rose from 80 to 124 consecutive samples. The archived real display already contained a run of 16 wrong labels. The largest number of consecutive wrong outputs does not equal a physical duration between two independently observed events. The study leaves the live tower unchanged. A subsequent test should compare evidence from sufficiently different aspects or independent views on held-out trajectories, and track the cost of giving no answer.

## Data and reproduction

Local `votes` rows preserve the input vote, release, age in seconds, support, reason, reference, series ID and sample index under every policy. Simulator support is used after the release for scoring. The archived display records no age. The summary reports label gains and losses relative to immediate voting and tracks held labels older than 300 ms. The SQLite file includes the program digest and source database digests. Do not add these private databases to version control.

```powershell
python -B -m airwatch.check_vote_persistence
python -B -m unittest airwatch.test_vote_persistence
python -B -m airwatch.vote_persistence Results/paired.sqlite Results/measurements.sqlite Results/votes.sqlite Results/votes.csv --reference "A320 family"
```

Regeneration needs the [paired testbed database](PAIRED_MODELS.md#running-the-study) and the [original local database with its field channel](ANALYSIS_DATA.md#reproduction-and-privacy). The reference is for the one known field family only. No field camera pose, clock, speed or altitude is inferred here.
