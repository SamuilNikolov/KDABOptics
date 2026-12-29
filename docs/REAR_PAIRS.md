# Looking for both engines after an aircraft passes

**On the Bucharest sunset recording, a rear-view search localized both engines on five of 19 scorable frames. The previous frontal search had no correct pairs.** The new search still chose the wrong pair 14 times. Wires in front of the runway repeatedly beat the aircraft. Raising the score threshold made this worse.

[Thresholds and errors](metrics/rear_pairs.csv) · [Search](../airwatch/rear_match.py) · [Review protocol](../airwatch/rear_review.py) · [Original recordings and credits](REAL_PASSES.md#media)

## A different target from tracking

The [earlier audit](PAIR_CONTEXT.md#can-the-tracker-recover-later-in-the-recording) found no confirmed frontal proposals after ten seconds on the Bucharest clip. This test asks whether a different detector can localize two landmarks on the receding aircraft. It ignores aircraft type, identity, feed and previous detections.

Choose 24 samples per clip from the rear portion of both recordings. Review unmarked frames on a 480-pixel-wide grid before running the new matcher. Mark the center of each visible engine exit. Leave both coordinates missing when blur, smoke, a post, fencing or a complete obstruction prevents a confident pair. One Birmingham example provides the only template and is excluded from scoring. Birmingham then has 19 scorable and four uncertain frames. Bucharest has 19 scorable and five uncertain. These are approximate single-reviewer marks.

For each scored frame take the larger of the two endpoint errors and divide by the reviewed engine spacing. Count success only if **both** predictions fall within 10% of that spacing. Search the full frame at 17 spacings from 22 to 185 pixels, without a track prior. Resize each candidate scale to a nominal spacing of 24 pixels. The output pair is horizontal. The form of the detector favors nearly level aircraft.

| Highest scoring proposal, no cutoff | Birmingham / 19 | Bucharest / 19 |
|---|---:|---:|
| Prior front search, before rejection | 3 | 0 |
| Rear grayscale correlation | 3 | 0 |
| Rear edge correlation | 4 | 0 |
| Average of the two correlations | 4 | 0 |
| Two locally dark spots with a center cue | 8 | 4 |
| Equal weight on appearance and spots | 16 | 5 |

The front comparator uses even the archived ambiguous or weak coordinates before rejection. The earlier tracking tests counted accepted or reviewed proposals with different criteria. These counts should not be compared directly. The new search always returned a candidate here with no cutoff. The combined method issued four and five unscorable pairs in addition to its scored predictions.

At a 0.65 combined cutoff the Birmingham detector kept just two correct pairs, no incorrect pairs and no uncertain pairs. In Bucharest it kept zero correct, three incorrect and three uncertain. The five successful untuned Bucharest localizations fell to four with a stricter 5% geometric tolerance. The search for all five alternatives together took a median 36.84 ms in Birmingham and 49.11 ms in Bucharest on this laptop. This excludes decoding and grayscale conversion.

Birmingham is a within-clip check, including frames before the chosen seed. Bucharest is a different recording with a different aircraft and illumination, already familiar from previous experiments. This is an exploratory transfer check with two videos, no surveyed camera and no independent metric truth. It does not validate a live classifier, absolute range, speed or interference detection.

## Reproduce with local review

```powershell
python -B -m airwatch.rear_review Results/context.sqlite Results/bhx.webm Results/bbu.ogv Results/review --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.rear_study Results/context.sqlite Results/bhx.webm Results/bbu.ogv Results/review/labels.csv Results/rear.sqlite Results/rear_pairs.csv
python -B -m unittest airwatch.test_rear_match
```

Use a future deadline. Read the labeled frame number on each panel and record `source,frame,status,x1,y1,x2,y2`. Coordinates start at the upper-left of the image inside its border. The first engine is left of the second. Use `seed` at Birmingham frame 702 and `both` for confident pairs. Leave the last four fields blank for `blur`, `smoke`, `post`, `fence`, `occluded` or `unknown`. A new review may differ. The private version 1 archive preserves file digests, presentation times, manual coordinates and the raw proposals. Match by source, frame and method. The seed has no predictions. Retain the same label digest for paired comparisons. Only aggregate tables are public.
