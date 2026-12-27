# Offline real-video checks

[Pretrained generic detector on all 88 checks](COCO_AIR.md)

A pan or zoom can move the entire background through the fixed tower tracker. These tests measure transfer to that situation. The figures are sparse checks on individual clips, not estimates of airport-wide accuracy. There is no synchronized ADS-B, surveyed camera pose or independent position truth for these videos. Do not derive metres, speed, identity or spoofing performance from them.

## Media and attribution

Use the original WebM files from these pages. Only the numerical annotations and aggregate results are included here. Contact sheets, video, audio and per-frame output stay local. The analysis samples, scales and sometimes crops frames for review. No endorsement by the creators is implied.

| Alias | Source and author | License | SHA-256 of original |
|---|---|---|---|
| levec | [Cessna 172 takeoff at LJCL (Levec)](https://commons.wikimedia.org/wiki/File%3ACessna_172_takeoff_at_LJCL_%28Levec%29.webm) by Miha Lesjak | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | `946b37fb764df381bd8a486746b08c4e0303ae04a7c5e3de0ae93b876a3faee9` |
| pdx | [Spirit Airlines A320neo landing at Portland](https://commons.wikimedia.org/wiki/File%3ASpirit_Airlines_A320neo_%28N902NK%29_Landing_Portland_Airport_%28PDX%29.webm) by PDX Aviation - HD(ish) Plane Spotting | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | `99ec6caa0e4cd7adaa9ba54832af4b1ca06bf2c935ffa06abffd295f02512740` |
| accra | [Flight landing](https://commons.wikimedia.org/wiki/File%3AFlight_landing.webm) by Knowledge and philosophy | [CC0](https://creativecommons.org/publicdomain/zero/1.0/) | `cc08254a9c8e87c867e269723022bc0daba466ed96bb4bc236430819bd607f78` |
| delta | [Delta Air Lines A330-300 landing at Portland](https://commons.wikimedia.org/wiki/File%3ADelta_Air_Lines_N809NW_A330-300_Landing_Portland_Airport_%28PDX%29.webm) by PDX Aviation - HD(ish) Plane Spotting | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | `0873a909bcffe5be8ac8967157b1746527a24e7095efece942593f3d5163b6d8` |
| cve | [Cessna 182, Tour de Sky, clip 02](https://commons.wikimedia.org/wiki/File:Cessna_182_(OH-CVE)_Tour_de_Sky_2014-08-10_02.webm) by MKFI | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | `e7b90218ba1ce74b2921e9b4e78eac8d7b5a83d5f061e920d8b01c1fde6db67b` |
| eko | [Cessna 182, Tour de Sky, clip 01](https://commons.wikimedia.org/wiki/File:Cessna_182_(OH-EKO)_Tour_de_Sky_2014-08-10_01.webm) by MKFI | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | `df8e16c6395b8616f8b199a6e4fbefb9a41cf03a6625acd8a74a8ab31d56d5c2` |

## Replay

From the repository root, use the existing recognition environment plus ffprobe on PATH. Verify the original file digest against the table. Substitute each model name and use a distinct output file per pass.

```powershell
python -B -m airwatch.footage Results/pdx.webm Results/pdx-bundled.jsonl --model bundled
python -B -m airwatch.footage_score pdx Results/pdx-bundled.jsonl
```

- The unchanged tower profiles are `bundled` (Silhouette) and `guarded` (requires local Guarded 811 weights). Use explicit names to prevent fallback. Only pixels, time and nominal sensor parameters enter recognition. Landscape tower input assumes a fixed rectilinear 12° field for compatibility. Actual optics are unknown.
- Experimental `sky` produces up to three independent grayscale edge proposals per frame. `clear` adds a horizontal clutter test. They do not classify or track. Track −1 is a sentinel. These alternatives ignore camera intrinsics and can process portrait frames. Grayscale removes hue as an input but livery contrast still affects edges.
- Sample decoded frames 0, 3, 6, … using their presentation timestamps. Check decoded count and strictly increasing timestamps. Throughput includes video decoding and output writing, excludes hashing, timestamp extraction and model initialization, and was measured alongside a CPU benchmark. It is not end-to-end live latency.
- [Sparse annotations](../airwatch/footage_score.py) were estimated by eye on unmarked contact sheets. Use native pixels at Levec and four times 480 × 270 sheet coordinates at Portland. Each frame has one primary target. At most one box can match, by highest intersection over union (IoU) ≥ 0.50. Unmatched proposals can include other aircraft, fragments or scenery. A wrong type on an unmatched box is not a classification error on the primary aircraft. The Cessna reference is family-level only. Exact subtype is unknown.

## Development clips

| Clip | Decoded frames and timestamp range | Samples | Guarded rows and typed subset | Bundled rows and typed subset |
|---|---|---:|---|---|
| Levec, 640 × 480 | 2,037 at 0.007–67.874 s | 679 | 165, including 12 DA62 on one track | 0 |
| Portland A320neo, 1920 × 1080 | 1,763 at 0.003–60.071 s | 588 | 104, including 38 A320neo on two tracks | 28, including one DA62 |

Rows may repeat the same object across frames. At Levec frame 1860 the DA62 box had zero intersection with the visible Cessna. The tracker had latched onto a much larger background feature. The table below counts localized primary targets, with unmatched box counts in parentheses.

| Sample | Bundled | Guarded | Sky | Clear |
|---|---:|---:|---:|---:|
| Cessna, 11 small targets | 0 (0) | 0 (7) | 2 (2) | 1 (1) |
| A320neo, 7 clean approaches | 1 (0) | 3 (0) | 7 (0) | 7 (0) |
| A320neo, 5 partial views | 0 (0) | 0 (0) | 0 (2) | 0 (0) |
| A320neo, 3 rollout views | 0 (0) | 0 (0) | 0 (9) | 0 (0) |

Guarded correctly released one A320neo label on the three matched samples. The other two and the single bundled match were unresolved. Neither proposal method releases type. Reducing the overlap requirement to 0.25 did not change localization counts here. The stricter clutter test reduced full-clip proposals from 676 to 38 at Levec and from 1,015 to 271 at Portland. Fewer proposals also meant losing one small target. Keep the tower default unchanged.

## Independent checks

The proposal rules were fixed before viewing the next two clips. The Accra video is a portrait passenger-window view with part of the recording aircraft's wing visible. Across 12 visually inspected frames (30 through 1020 every 90 frames), no separate external aircraft was identified. Sky generated 35 proposals on 12 frames and Clear still produced 15 on seven. Across all 372 sampled frames from 1,114 decoded frames (0.003–37.140 s), the counts were 1,024 and 349. Only the reviewed frames are negative controls. The remaining rate is too high to use a proposal as an alarm.

The Delta A330-300 recording comes from the same creator and airport as the A320neo. Its tree line, occlusions and aircraft type differ. On 598 samples (1,794 frames at 0.003–59.896 s), Guarded produced 142 rows, including seven C172P releases on one track. Bundled gave three unresolved rows. Sky and Clear produced 629 and five proposals. **None of the four methods localized the target on any of nine approach or two rollout checks**, even at 0.25 IoU. Unmatched counts across those 11 frames were 1 Guarded, 0 Bundled, 12 Sky and 0 Clear. The other aircraft in this video make clip-level label counts unsafe to interpret as target-specific confusion. The known classes exclude the A330. Cropped and heavily occluded views were left out of this check.

The 37 positive samples and 12 negative checks were annotated by a single reviewer. They are correlated within clips. A repeat after tuning on the failures must be marked exploratory. The next useful test is near the tree line, where the assumption of smooth sky on every side of an aircraft fails.

## Tree-line follow-up

The first rules rejected aircraft if the region below them contained branches. The new `--model treeline` option checks for clear air above, a deeper central structure and thinner, roughly level outboard edges. This is an experimental, untyped location proposal. The geometric constraints can miss turns, small objects and aircraft that merge with branches. The A330 clip informed this design, so these are repeat development checks.

| Target group | Matched primary targets | Other proposals |
|---|---:|---:|
| A320neo clean approach | 7/7 | 0 |
| A320neo partial | 0/5 | 0 |
| A320neo rollout | 0/3 | 2 |
| A330-300 approach | 4/9 | 0 |
| A330-300 rollout | 0/2 | 0 |
| Small Cessna | 0/11 | 1 |
| Accra negative checks | 4/12 frames with a false proposal | 5 |

The four recovered A330 frames were 276, 384, 492 and 600, with IoU from 0.91 to 0.97. Full-clip proposal totals were 341 at Portland for the A320neo, 158 for the A330, 55 at Levec and 80 at Accra. The new rule lost the one Levec match that Clear found. Use `python -B -m airwatch.footage_score accra Results/accra-treeline.jsonl` for the 12 negative frames. No field-ready alert or aircraft identification follows from these proposals.

## Suppressing unsupported type labels

The [label support check](../airwatch/label_support.py) retains an existing label only if a grayscale proposal covers the same region at IoU ≥ 0.50. Match boxes one to one, highest overlap first. Require a current match and optionally one or two additional agreements on the same track and type in the previous two sampled frames. Reset history after a gap above 450 ms. The filter can abstain but never add a type. Both detectors use the same pixels and can make correlated mistakes. Use output from the same source video, stride and decode for both inputs.

```powershell
python -B -m airwatch.label_support Results/pdx-guarded.jsonl Results/pdx-treeline.jsonl
python -B -m unittest airwatch.test_label_support
```

Development replay with all 58 original typed rows visually reviewed. Counts below are typed rows retained. The three proposal variants Sky, Clear and Treeline gave identical counts on these rows.

| Source and tower | Original | Current overlap | At least 2 of 3 | All 3 |
|---|---:|---:|---:|---:|
| A320neo approach, Guarded, visually consistent A320neo | 38 | 34 | 30 | 22 |
| A320neo close-up, Bundled, DA62 on a fragment | 1 | 0 | 0 | 0 |
| Levec, Guarded, DA62 on scenery | 12 | 0 | 0 | 0 |
| A330 rollout, Guarded, C172P on a fragment | 7 | 0 | 0 | 0 |

The single-frame rule suppressed all 20 unsupported releases at a cost of four apparently correct releases. Additional persistence cost more without removing any further reviewed errors. These are four clips/profile combinations with repeated frames from just five typed tracks, not 58 independent flights. This review checked where the boxes lay and whether labels were consistent with the visible aircraft. It did not independently measure exact IoU on every typed frame. The original sparse localization scores above still apply.

**Open-set limitation.** The A330 was outside the training classes. The C172P boxes covered small parts of it. No full A330 detection was given a known type in the reviewed sample. Rejecting fragment boxes therefore does not demonstrate recognition of an unknown aircraft with a correctly sized box. A full-size box with the wrong label can pass this gate. Test that case separately before enabling this on live imagery.

## Pan compensation for small targets

The experimental [pan option](../airwatch/pan_motion.py) aligns the last two grayscale frames with the current view using sparse optical flow and a robust similarity transform. Require residual motion against both frames. A local brightness envelope suppresses minor registration errors at edges. Up to three small, untyped proposals survive. When background alignment fails the module abstains.

```powershell
python -B -m airwatch.footage Results/levec.webm Results/levec-pan.jsonl --model pan
python -B -m airwatch.footage_score levec Results/levec-pan.jsonl
```

On the 11 Levec anchors, the pan method matched 5 targets at IoU ≥ 0.50 and 8 at IoU ≥ 0.25. The smallest matched reference at 0.50 was 28 pixels wide. The original tower profiles located none, and Sky found two. The new method also produced six unmatched boxes in the 11 samples, including fragments. It issued 393 proposals over the entire recording. On the 12 Accra negative checks it produced three false proposals, all in a single frame. It found none of the 26 Portland airliner samples, with 11 unmatched boxes on each clip. This is a small-target experiment, not a general replacement. The measured processing rate was about 29 samples/s at Levec and 19–20 samples/s on the Portland recordings, under concurrent CPU load.

**New Cessna footage.** After implementing pan compensation, we added two more recordings, both of Cessna 182 aircraft taxiing at an air show. These feature much larger targets amid parked aircraft. One is mostly white and one is strongly colored. The recordings are from the same event and creator. They do not independently replicate the distant Levec flyby.

| Alias | Native video | Sampled frames | Manual checks | Pan unmatched | Guarded unmatched |
|---|---|---:|---:|---:|---:|
| cve | 1920 × 1080, 236 frames, 0.003–9.403 s | 79 | 9 | 4 | 1 |
| eko | 1920 × 1080, 416 frames, 0.003–16.603 s | 139 | 15 | 10 | 2 |

None of Pan, Sky, Treeline, Guarded or Bundled localized the primary aircraft in these 24 taxi samples at IoU ≥ 0.50. The manual checks start at frame 12 and continue every 27 frames through the last available sample, using four times the visible bounds on 480 × 270 contact sheets. The remaining gap is aircraft localization against ground clutter across a much wider range of apparent sizes.

## Classifier with known boxes

The [crop audit](../airwatch/crop_audit.py) provides a manually estimated center and width for each visible primary aircraft, excluding the five partial A320neo views. It feeds grayscale contrast and the original motion channel into each detail network. **These results cannot be counted as automatic detections.** The supplied location removes the search step. The tower's later segmentation, track history and label rules are absent.

Use the five original landscape clips under their source aliases in one directory. Omit `--robust` to run only the bundled model.

```powershell
python -B -m airwatch.crop_audit Results --robust
python -B -m unittest airwatch.test_pan_motion airwatch.test_crop_audit
```

A background maximum is an abstention. The top prediction otherwise names the highest scoring type. Strict requires a softmax score of at least 0.90. Consistent also requires all three crop widths (90%, 100%, 112%) to select that type with at least 0.70 each. These scores have not been calibrated on field data.

| Detail network and rule | Correct, 21 known | Wrong, 21 known | Abstained, 21 known | Wrong, 35 unknown |
|---|---:|---:|---:|---:|
| Bundled, top | 3 | 2 | 16 | 0 |
| Robust811, top | 1 | 7 | 13 | 8 |
| Either, strict | 0 | 0 | 21 | 0 |
| Either, consistent | 0 | 0 | 21 | 0 |

Known samples include 11 Cessna 172 family views and 10 A320neo views. The 35 unsupported views are 11 A330 and 24 Cessna 182 samples. Robust811 assigned C172P to six A330 and two C182 crops. Both stricter policies rejected **every** sample, losing all correct type releases. An empty stream of labels would be misleading evidence of unknown-type recognition. The sparse annotations, large change of apparent scale, handheld motion and repeated samples prevent extrapolating these counts to the rooftop.

## Crop filtering and the motion channel

The [paired sampling check](../airwatch/crop_sampling.py) repeats the manually located crop audit with two changes, separately and together. Area filtering first reduces each image plane with OpenCV area interpolation when the requested span exceeds 64 pixels, preserving the crop center. The still variant zeros the motion input after normalizing the two channels. It keeps grayscale intensity. No new training is involved.

```powershell
python -B -m airwatch.crop_sampling Results --robust
python -B -m unittest airwatch.test_crop_sampling
```

These development results use the same 21 known and 35 unknown views. The table uses the highest score, with background as abstention. Gains and losses count matched changes in *correct* known labels relative to that network's original inputs.

| Detail network | Inputs | Known correct | Known wrong | Correct gained / lost | Unknown wrong |
|---|---|---:|---:|---:|---:|
| Bundled | Original | 3 | 2 | 0 / 0 | 0 |
| Bundled | No motion | 10 | 0 | 7 / 0 | 27 |
| Bundled | Area | 1 | 1 | 0 / 2 | 0 |
| Bundled | Area, no motion | 6 | 1 | 4 / 1 | 11 |
| Robust811 | Original | 1 | 7 | 0 / 0 | 8 |
| Robust811 | No motion | 0 | 8 | 0 / 1 | 13 |
| Robust811 | Area | 1 | 7 | 0 / 0 | 7 |
| Robust811 | Area, no motion | 0 | 8 | 0 / 1 | 12 |

The 10 bundled successes without motion were all from the same A320neo flight. All 11 known C172 frames remained unresolved. Every A330 sample and 16 of 24 C182 samples received an incorrect known label. Requiring a 0.90 class score left a single correct release and no incorrect ones for this variant. The three-width rule produced the same result. All other variants abstained on every sample under either strict rule. The original-input counts reproduced the earlier crop audit. Removing motion is unsafe as a blanket solution to a moving background, and the 10/10 result on one aircraft does not establish livery independence.

## One primary subject per frame

The [primary option](../airwatch/primary_proposal.py) uses one grayscale image and one common edge map for the two static rules. It chooses the largest qualifying outline by area from Clear (at least 4.5% of frame width) and Treeline (at least 12%). When neither qualifies, it takes the strongest pan-compensated motion proposal. It always advances the motion history, even when the static branch returns a box. There is no type, aircraft count, camera calibration or location input. This rule can return only one subject, so it is unsuitable for separating multiple aircraft.

[Per-clip results](metrics/pulse/primary_footage.csv) for **61 target samples and 12 negative samples**. IoU ≥ 0.50. The one-box versions of earlier methods simply retain the first proposal of each stored replay to control for the new limit.

| Rule | Located | Missed | Unmatched on target frames | Boxes on negatives | Negative frames with boxes | Processing seconds |
|---|---:|---:|---:|---:|---:|---:|
| Sky, up to three | 9 | 52 | 97 | 35 | 12 | 51.6 |
| Sky, first | 9 | 52 | 38 | 12 | 12 | 51.6 |
| Treeline, up to three | 11 | 50 | 8 | 5 | 4 | 54.8 |
| Treeline, first | 11 | 50 | 7 | 4 | 4 | 54.8 |
| Pan, up to three | 5 | 56 | 42 | 3 | 1 | 108.8 |
| Pan, first | 5 | 56 | 21 | 1 | 1 | 108.8 |
| Primary | 16 | 45 | 21 | 3 | 3 | 139.0 |

The combined rule localized 5/11 Levec, 7/15 A320neo and 4/11 A330 frames. **Both C182 taxi clips still failed on all 24 targets.** Relative to Treeline with one box, gaining five matches cost 14 additional unmatched boxes. The same six clips informed this experiment. These results are exploratory and do not establish generalization, aircraft classification or the quality of an ADS-B comparison.

The measured 2,455 sampled frames took 139 s combined, about 17.7 processed samples/s, with clip rates of 12.8–25.0. Prior rule timings are from the original runs. Limiting stored proposals does not reduce their recorded runtime. Concurrent load varied. This rate includes decoding skipped frames and writing rows and excludes timestamp extraction and hashing. It does not establish live 30 fps.

To repeat, use the original files from the source ledger in a local directory under the six aliases, with fresh output names. The [scorer](../airwatch/primary_score.py) checks frame indices, digests across replays, sample count, proposal totals, dimensions and presentation times before comparing the anchors.

```powershell
$d = 'Results/footage'
foreach ($clip in 'levec','pdx','delta','cve','eko','accra') {
    foreach ($model in 'sky','treeline','pan','primary') {
        python -B -m airwatch.footage "$d/$clip.webm" "$d/$clip-$model.jsonl" --model $model |
            Set-Content -Encoding utf8 "$d/$clip-$model-stats.json"
    }
}
python -B -m airwatch.primary_score "$d"
python -B -m unittest airwatch.test_primary_proposal airwatch.test_footage airwatch.test_pan_motion
```

## Support from earlier frames

A second pass tested whether a candidate resembled a box in the previous one or two samples. The [filter](../airwatch/primary_support.py) accepts only earlier samples within 350 ms. It checks width and height ratios and center displacement with a time-dependent tolerance. It stores every raw candidate including blanks. A suppressed box can support a later one. Nothing is carried forward through a missing current detection. The comparison cannot establish identity.

| Required support | Located / 61 | Unmatched on target frames | Negative frames with boxes / 12 | All proposals over 2,455 samples |
|---|---:|---:|---:|---:|
| None | 16 | 21 | 3 | 1,320 |
| Previous sample | 14 | 6 | 0 | 674 |
| Either of last two | 14 | 8 | 0 | 736 |
| Both of last two | 12 | 5 | 0 | 557 |

Requiring the previous sample removed 15 unmatched proposals at the cost of one small C172 and one A330 match. It preserved all seven detected A320neo targets. The C182 taxi clips still had no matches. Zero proposals on the 12 negative anchors is a limited result. The Accra clip still had two proposals elsewhere, and the remaining frames have no independent labels.

The optional `--model supported` uses the previous sample. A fresh decode of all six videos matched the offline filter on every one of 2,455 samples, including empty frames and presentation times. It took 141.7 s of processing, or 17.3 samples/s. This is a development check on reused material. It cannot demonstrate a field false-alarm rate or real-time type recognition.

[Per-clip comparison](metrics/pulse/primary_support.csv). After the earlier Primary replays, run the following from the configured project root.

```powershell
python -B -m airwatch.primary_support Results/footage
python -B -m airwatch.footage Results/footage/levec.webm Results/footage/levec-supported.jsonl --model supported
python -B -m unittest airwatch.test_primary_support airwatch.test_primary_proposal airwatch.test_footage
```

## New airport check at Canberra

A previously unused [Virgin Australia 737 landing at Canberra](https://commons.wikimedia.org/wiki/File:Boeing_737_operated_by_Virgin_Australia_lands_at_Canberra_Airport.webm) by Shkuru Afshar, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), was tested after fixing the four proposal rules. The original WebM has SHA-256 `b3dfb376dffe26d5f930042d0804bf4aef525022f146b81e657603c38f1aaf5c`. Save locally as `cbr.webm`. The 1,280 × 720 video contains 1,165 frames from 0.003 to 38.842 s. The landing aircraft, a parked airliner and foreground aircraft are different objects. Only the arriving 737 family aircraft is the target.

Before running inference, one reviewer estimated [native-pixel boxes](../airwatch/canberra.py) on unmarked contact sheets and cropped strips every 60 frames starting at frame 30. Four substantially obscured frames (270, 870, 1050, 1110) were excluded. The 15 retained targets include three distant sky views, seven against terrain and five on the ground. The first target spans about 31 pixels horizontally. Treat the airframe bounds as approximate, especially where the tail blends into terrain. Media and cropped previews remain local.

**All four rules missed every target**, even at IoU 0.25. Prior-frame support reduced full-clip proposals from 143 to 62 and unmatched boxes at the labeled anchors from four to three. It did not recover an aircraft. Other visible aircraft can count as unmatched. The clip cannot establish absence of false positives or validate an aircraft position.

| Frozen rule | Localized / 15 | Unmatched at anchors | Processing time for 389 samples |
|---|---:|---:|---:|
| Primary | 0 | 4 | 27.18 s |
| Supported | 0 | 3 | 23.37 s |
| Pan | 0 | 6 | 19.95 s |
| Treeline | 0 | 0 | 10.06 s |

[Aggregate results](metrics/pulse/canberra.csv). Both support implementations matched on all 389 samples. Timing under concurrent load varied, so the difference between Primary and Supported does not imply acceleration. This clip is now development material for subsequent methods.

```powershell
$d = 'Results/footage'
foreach ($model in 'primary','supported','pan','treeline') {
    python -B -m airwatch.footage "$d/cbr.webm" "$d/cbr-$model.jsonl" --model $model |
        Set-Content -Encoding utf8 "$d/cbr-$model-stats.json"
}
python -B -m airwatch.canberra "$d"
python -B -m unittest airwatch.test_canberra
```
