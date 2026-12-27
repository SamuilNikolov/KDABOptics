# Offline real-video checks

A pan or zoom can move the entire background through the fixed tower tracker. These tests measure transfer to that situation. The figures are sparse checks on individual clips, not estimates of airport-wide accuracy. There is no synchronized ADS-B, surveyed camera pose or independent position truth for these videos. Do not derive metres, speed, identity or spoofing performance from them.

## Media and attribution

Use the original WebM files from these pages. Only the numerical annotations and aggregate results are included here. Contact sheets, video, audio and per-frame output stay local. The analysis samples, scales and sometimes crops frames for review. No endorsement by the creators is implied.

| Alias | Source and author | License | SHA-256 of original |
|---|---|---|---|
| levec | [Cessna 172 takeoff at LJCL (Levec)](https://commons.wikimedia.org/wiki/File%3ACessna_172_takeoff_at_LJCL_%28Levec%29.webm) by Miha Lesjak | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | `946b37fb764df381bd8a486746b08c4e0303ae04a7c5e3de0ae93b876a3faee9` |
| pdx | [Spirit Airlines A320neo landing at Portland](https://commons.wikimedia.org/wiki/File%3ASpirit_Airlines_A320neo_%28N902NK%29_Landing_Portland_Airport_%28PDX%29.webm) by PDX Aviation - HD(ish) Plane Spotting | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | `99ec6caa0e4cd7adaa9ba54832af4b1ca06bf2c935ffa06abffd295f02512740` |
| accra | [Flight landing](https://commons.wikimedia.org/wiki/File%3AFlight_landing.webm) by Knowledge and philosophy | [CC0](https://creativecommons.org/publicdomain/zero/1.0/) | `cc08254a9c8e87c867e269723022bc0daba466ed96bb4bc236430819bd607f78` |
| delta | [Delta Air Lines A330-300 landing at Portland](https://commons.wikimedia.org/wiki/File%3ADelta_Air_Lines_N809NW_A330-300_Landing_Portland_Airport_%28PDX%29.webm) by PDX Aviation - HD(ish) Plane Spotting | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | `0873a909bcffe5be8ac8967157b1746527a24e7095efece942593f3d5163b6d8` |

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
