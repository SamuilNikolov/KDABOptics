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

## Keep the tracking history

The [follow-up](metrics/context_order.csv) holds the cutoff at 0.40 and changes only where it acts. **Filtering the output after tracking retained 42 of 47 confirmed pairs at sunset, up from 13.** The original tracker still maintains its internal history, even when the appearance check suppresses a published result. That history allows a real pair to reappear without waiting to satisfy the restart rule again. It can also propagate a wrong association internally.

| Natural sequence | Original confirmed / wrong / uncertain | Before, intensity | After, intensity | After, edges |
|---|---:|---:|---:|---:|
| Birmingham | 72 / 50 / 2 | 72 / 0 / 2 | 72 / 0 / 2 | 72 / 0 / 2 |
| Bucharest | 47 / 16 / 0 | 13 / 0 / 0 | 42 / 0 / 0 | 25 / 0 / 0 |

In a stress test, withhold half a second or 1.5 seconds of observations starting at every whole second after the seed where the entire gap fits. Keep the start and exclude the end from the masked interval. Replay all methods from the beginning. Each method sees the same remaining proposals.

| Source and outage | Schedules hitting a proposal / planned | Original mean confirmed | Before, intensity | After, intensity | After with any wrong |
|---|---:|---:|---:|---:|---:|
| Birmingham 0.5 s | 37 / 51 | 71.31 | 71.31 | 71.31 | 0 / 51 |
| Birmingham 1.5 s | 46 / 50 | 69.58 | 69.58 | 69.58 | 0 / 50 |
| Bucharest 0.5 s | 31 / 39 | 46.44 | 12.90 | 41.51 | 0 / 39 |
| Bucharest 1.5 s | 38 / 38 | 44.58 | 13.11 | 39.92 | 0 / 38 |

The means include every schedule, including masks with no proposals. At least one uncertain Birmingham release remained in 100 of 101 artificial outages. These are correlated, deterministic perturbations of **two recordings** already used to choose the check. They provide no new independent validation. A weak background match could still coincide with a wrong pair, especially after a camera pan or change in scale. No live deployment changed.

## Reproduction

Use the review and provenance files from the studies linked above. The local version 1 database stores source and code hashes, frame numbers, times, the original proposal, context fractions, both scores, processing milliseconds, release decisions, review and failure reason. Join on source and frame. Count distinct recordings separately from repeated frames or settings. Keep the database, media and labels local.

```powershell
python -B -m airwatch.pair_context Results/bhx.webm Results/transfer.sqlite Results/bhx-labels.csv Results/relock_transfer.local.json Results/bbu.ogv Results/sunset.sqlite Results/bbu-labels.csv Results/sunset_check.local.json Results/context.sqlite Results/pair_context.csv
python -B -m unittest airwatch.test_pair_context
python -B -m airwatch.context_order Results/context.sqlite Results/order.sqlite Results/context_order.csv
python -B -m unittest airwatch.test_context_order
```

For the follow-up, join by source, outage start offset, duration, frame and method through the local `joined` view. The seed stays in `observations` only. The public counts of gained and lost releases use the original rule with the same mask. The columns beginning with `only_` compare before and after processing of the same cue. They apply only on the after rows.
