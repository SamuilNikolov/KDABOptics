# Does the area around a pair of engines still match?

**A second check removed the wrong releases on both recordings at a correlation cutoff of 0.40.** Coverage depended strongly on the recording. At Birmingham the tracker kept all 72 confirmed pairs and two uncertain ones. At Bucharest it kept 13 of 47 confirmed pairs. At the end of each clip the tracker went more than 38 seconds without a confirmed pair.

[All 22 comparisons](metrics/pair_context.csv) · [Replay](../airwatch/pair_context.py) · [Media credits](REAL_PASSES.md#media)

## What was measured

Use the previously reviewed whole-frame proposals for [Birmingham at dusk](CONTINUOUS_PAIR.md) and [Bucharest in low sunlight](SUNSET_TRANSFER.md). The manually placed initial pair serves as the reference and is excluded from the counts. The unchanged restart rule needs three consistent candidates after a gap over one second and checks the proposed spacing against the last accepted pair.

Rotate and rescale each patch so the candidates lie horizontally 64 pixels apart in a 144 by 80 patch. Remove two discs of radius 0.36 apparent engine spacings. Require at least 65% of the remaining area in both images. Compare the original seed and candidate by either normalized intensity correlation or correlation of summed Sobel magnitudes in 8 by 8 cells. The latter excludes a further one-pixel border around the mask and requires at least 20 valid pixels in a cell. An undefined score withholds the pair. The surroundings can include sky and ground. The cues share an image and the estimated centers, so agreement is correlated.

Screen every proposal before updating the tracker. Only score the resulting decisions after all streams are complete. Verify the original decisions exactly against the frozen archives first. All thresholds here are exploratory on these two clips.

| Place and screen | Confirmed | Wrong | Uncertain | Longest gap, seconds |
|---|---:|---:|---:|---:|
| Birmingham, original | 72 | 50 | 2 | 41.78 |
| Birmingham, edges ≥0.40 | 72 | 0 | 2 | 41.78 |
| Birmingham, edges ≥0.70 | 72 | 0 | 0 | 41.78 |
| Birmingham, intensity ≥0.40 | 72 | 0 | 2 | 41.78 |
| Bucharest, original | 47 | 16 | 0 | 30.48 |
| Bucharest, edges ≥0.25 | 37 | 5 | 0 | 30.48 |
| Bucharest, edges ≥0.40 | 13 | 0 | 0 | 38.64 |
| Bucharest, intensity ≥0.40 | 13 | 0 | 0 | 38.64 |

Each Birmingham screen has 387 scheduled opportunities. Each Bucharest screen has 335. Gaps use presentation time from the seed or most recent confirmed release to the next confirmation or the final sampled frame. The archive separates absent, weak and ambiguous proposals from rejected pairs, pending restarts, missing context and failed appearance checks. One reviewer evaluated proposals. Neither clip supplies a calibrated range or time-aligned ADS-B reference. No field accuracy, livery independence or reliability estimate follows from two sequences.

## Reproduction

Use the review and provenance files from the studies linked above. The local version 1 database stores source and code hashes, frame numbers, times, the original proposal, context fractions, both scores, processing milliseconds, release decisions, review and failure reason. Join on source and frame. Count distinct recordings separately from repeated frames or settings. Keep the database, media and labels local.

```powershell
python -B -m airwatch.pair_context Results/bhx.webm Results/transfer.sqlite Results/bhx-labels.csv Results/relock_transfer.local.json Results/bbu.ogv Results/sunset.sqlite Results/bbu-labels.csv Results/sunset_check.local.json Results/context.sqlite Results/pair_context.csv
python -B -m unittest airwatch.test_pair_context
```
