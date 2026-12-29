# A correct restart can disappear when a gate gets stricter

**On a backlit Bucharest arrival, a continuous scale check removed 16 wrong releases but created five new ones.** It also lost 34 of 47 confirmed pairs. A fixed score threshold of 0.80 eliminated every wrong release in this recording, at the same cost of 34 confirmed pairs. This is a transfer check of the [previous Birmingham study](CONTINUOUS_PAIR.md).

[Counts and failure reasons](metrics/sunset_check.csv) · [Source and credit](REAL_PASSES.md#media) · [Replay](../airwatch/sunset_check.py)

## Test on a different feature sequence

Use the existing Bucharest recording by Gabinho, previously used in classification experiments. This is its first use in this transfer test. A visual check of Bremen found very small engine spacing on frontal views and substantial overlap in profile. It was screened out before matching. No Bremen result enters the counts. The Bucharest seed was selected visually for clear separation against the low sun.

Keep the original matching scales, ambiguity limits and full-frame search at 480 by 352. A manual pair at 21.12 presentation seconds seeds the tracker. Sample every third decoded image through 61.32 s. The seed is excluded. Check every observed proposal on marked crops before joining the labels to outputs. A correct pair requires both marks on the two visible engines. One visual review found 52 such proposals and 80 wrong among 132. The remaining slots included 197 ambiguous, five weak and one absent proposal. This does not measure recall on frames without a proposal.

| Screen | Issued / 335 | Both engines | Wrong | Correct lost vs baseline | New wrong |
|---|---:|---:|---:|---:|---:|
| Original restart check | 63 | 47 | 16 | 0 | 0 |
| Continuous scale ratio ≤1.25 | 18 | 13 | 5 | 34 | 5 |
| Score ≥0.80 | 13 | 13 | 0 | 34 | 0 |

The baseline restarted correctly at 26.88 s. Rejection changes the last accepted scale, so the continuous check can later accept a different sequence. Its restart at 40.80 s was wrong and yielded four more errors through 42.36 s. On the rear view, one mark often followed the fuselage. The score threshold never restarted. This is one compressed clip with changing apparent size, angle and obstructions. It supplies no calibrated metric distance or synchronized radio comparison. The next experiment should use a separate appearance check before accepting a new pair.

The [surrounding appearance check](PAIR_CONTEXT.md) compares the area outside both engine discs with the initial seed.

## Reproduction

Use a fresh output path and the verified local source. The first command saves a versioned archive with source and code hashes, coordinates, scores, presentation times, thresholds and all three decision streams. Review the numbered local crops in order and record one verdict for each in a CSV with columns `item,verdict` and values `both`, `wrong` or `uncertain`. The second command checks completeness and writes a local provenance file alongside the aggregate. Keep recordings, labels and per-frame decisions private.

```powershell
python -B -m airwatch.sunset_check Results/bbu.ogv Results/sunset.sqlite Results/sheets
python -B -m airwatch.sunset_check Results/bbu.ogv Results/sunset.sqlite Results/sheets --labels Results/labels.csv --csv Results/sunset_check.csv
```
