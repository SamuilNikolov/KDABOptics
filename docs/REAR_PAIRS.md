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

## Suppress straight lines

The [contrast follow-up](metrics/rear_contrast.csv) recovered **12 of 19** scorable pairs in Bucharest, up from five, with the same template and image scales. It gained seven and lost none. Birmingham improved from 16 to 17, adding two matches and losing one. The search still returned seven wrong pairs in Bucharest and two in Birmingham, plus results on all nine uncertain frames. The same frames informed this change, so the improvement needs a separate validation recording.

For each candidate center, measure how much darker it is than both neighbors four pixels away on the working grid. Require contrast both vertically and horizontally. A long horizontal wire should then score poorly in the horizontal test. Give this cue 60% weight and the original appearance score 40%. Test the two centers horizontally and with one pixel of opposite vertical offset each. Use the best tilt for the reported endpoints. The [matching implementation](../airwatch/rear_contrast.py) also tests diagonal checks and more permissive alternatives.

At a strict 5% endpoint tolerance the axial test gave 11 correct Birmingham pairs and seven Bucharest pairs. A 0.65 score cutoff removed all Bucharest candidates and left only four correct Birmingham pairs. The median elapsed time for all six alternative searches together was 76 ms in Birmingham and 101 ms in Bucharest. This exhaustive comparison is offline. The original combined method reproduced its stored scores and coordinates to within 0.000001.

## What does the axial search alone cost?

Run only the two-axis contrast and appearance matcher on the same 47 frames, excluding the seed. Time each frame four times on one CPU thread, rotating the order of methods between repeats and reversing frame order. Keep the source images in memory. The clock excludes video decoding, resizing to 480 pixels wide, grayscale conversion, tracking and display. Each cell below gives Birmingham then Bucharest. [Matched changes and timing distributions](metrics/axial.csv) · [Implementation](../airwatch/axial_search.py)

| Spacing grid | Correct / 19 | Median time (ms) | p95 time (ms) |
|---|---:|---:|---:|
| All 17 | 17 / 12 | 31.52 / 42.80 | 33.76 / 45.32 |
| Every second, nine | 14 / 10 | 18.42 / 24.85 | 20.44 / 27.12 |
| Every fourth, five | 5 / 3 | 12.15 / 15.90 | 13.34 / 17.95 |
| Five plus neighbors of the best | 13 / 4 | 15.49 / 21.79 | 23.33 / 32.25 |

All 188 nine-scale timing samples finished within 33.33 ms for this stage. The search lost four correct Birmingham and three Bucharest pairs while gaining one on each. At full resolution in scale, five of 92 Birmingham and all 96 Bucharest searches exceeded that budget. All four repeats returned the same coordinates. Two sets of repeated scores varied by at most 0.00000006, so the verification checks coordinates separately from floating point score tolerance. The 752 timings represent 47 images from two recordings. No whole-system frame rate follows from them.

## Parallel search at all 17 spacings

KD-464 split each image by candidate spacing across a fixed pool. All 1,692 searches gave the original coordinates. The largest absolute score change was below 0.00000006. This retains 17/19 and 12/19 correct pairs on the same development clips. [Paired timings](metrics/parallel_axial.csv) include the nine uncertain images as workload but exclude the template seed.

| Workers | Birmingham p95 ms | Bucharest p95 ms | Above 33.33 ms across both |
|---:|---:|---:|---:|
| 1 | 32.84 | 45.21 | 294 / 564 |
| 2 | 18.48 | 25.80 | 2 / 564 |
| 3 | 14.40 | 18.98 | 0 / 564 |

The three-worker maximum was 25.88 ms. The measurement covers one loaded grayscale image through proposal selection, including task dispatch. It excludes decoding, converting the frame, starting the pool, one warmup per worker count per block, other recognition tasks and rendering. OpenCV used one internal thread. No second image ran concurrently. Repeating all six worker orders twice and reversing frame order on alternating blocks gave 12 timings per image and worker count. Pair by source, frame and block. The private SQLite table preserves order, coordinates, score changes and elapsed seconds. These 47 images from two recordings cannot establish live tower throughput or accuracy on new flights.

The [sparse continuity check](REAR_SEQUENCE.md) tests whether recent pairs can filter the remaining wrong locations.

## Reproduce with local review

```powershell
python -B -m airwatch.rear_review Results/context.sqlite Results/bhx.webm Results/bbu.ogv Results/review --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.rear_study Results/context.sqlite Results/bhx.webm Results/bbu.ogv Results/review/labels.csv Results/rear.sqlite Results/rear_pairs.csv
python -B -m unittest airwatch.test_rear_match
python -B -m airwatch.rear_contrast_study Results/rear.sqlite Results/bhx.webm Results/bbu.ogv Results/contrast.sqlite Results/rear_contrast.csv
python -B -m unittest airwatch.test_rear_contrast
python -B -m airwatch.axial_study Results/contrast.sqlite Results/bhx.webm Results/bbu.ogv Results/axial.sqlite Results/axial.csv
python -B -m unittest airwatch.test_axial_search
python -B -m airwatch.parallel_axial Results/axial.sqlite Results/bhx.webm Results/bbu.ogv Results/parallel-axial.sqlite Results/parallel_axial.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_parallel_axial
```

Use a future deadline. Read the labeled frame number on each panel and record `source,frame,status,x1,y1,x2,y2`. Coordinates start at the upper-left of the image inside its border. The first engine is left of the second. Use `seed` at Birmingham frame 702 and `both` for confident pairs. Leave the last four fields blank for `blur`, `smoke`, `post`, `fence`, `occluded` or `unknown`. A new review may differ. The private version 1 archive preserves file digests, presentation times, manual coordinates and the raw proposals. Match by source, frame and method. The seed has no predictions. Retain the same label digest for paired comparisons. Only aggregate tables are public.
