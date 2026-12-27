# Real aircraft in poor visibility

This is a development comparison of aircraft **families**. It cannot measure identity, aircraft position or agreement with ADS-B. The recordings lack synchronized truth. Repeated frames in a pass are correlated. The sample contains one sunset landing and three individual bad-weather photographs. There is no measured rain rate.

## Frozen classifier

The [generic detector and motion fallback](HYBRID_REPLAY.md) provided a single primary proposal. Across 143 video checks and three still images, 92 proposals overlapped the marked target at IoU ≥ 0.5. Twelve other proposals missed the target or appeared on negative checks. The remaining 42 checks had no proposal. All decisions used the predicted box. Reference boxes were reserved for scoring and selecting the training subset of the separate transfer experiment.

On the [four additional recordings](REAL_PASSES.md) there were 45 located aircraft in 55 checks. The eight RGB agreements below consist of six Bremen, one Birmingham and one Portland frame, all 737 family. The sunset Airbus received no correct release. The previous three-size silhouette vote returned 5 agreements and 0 wrong families on these same 45 checks, including one sunset agreement. It produced zero labels on the three unmatched boxes.

| Review crop | Top family correct if forced | Correct released | Wrong released | Withheld | Labels on 3 unmatched boxes | Median ms per processed box across all sources |
|---|---:|---:|---:|---:|---:|---:|
| RGB 224 | 31 | 8 | 0 | 37 | 2 | 634 |
| Gray 224 | 24 | 7 | 1 | 37 | 2 | 631 |
| Gray with bounded stretch 224 | 23 | 7 | 2 | 36 | 2 | 620 |
| Gray 140 | 13 | 1 | 1 | 43 | 0 | 295 |

All three photos were located. RGB made one incorrect release and withheld two. All three grayscale variants withheld every photo. Removing chroma reduces a source of livery dependence. Markings, brightness, geometry, context and the original RGB detector can still carry airline cues. On the two C182 recordings the 100-way model has no C182 class. RGB returned seven wrong labels on 15 located checks. The A330 has a valid class but none of nine located checks cleared the release threshold. A withheld label gives no evidence that an unfamiliar airframe was identified.

[Per-source measurements](metrics/pulse/airframe_review.csv) · [Inference](../airwatch/airframe_review.py) · [Scoring](../airwatch/review_eval.py)

We tested [dubattim's aircraft DINOv2 model](https://huggingface.co/dubattim/aviation-intelligence-vit-fgvc/tree/b5bb6fb097fe7babf5b6decc43392cba32e115d1) using local safetensors. The [model card](https://huggingface.co/dubattim/aviation-intelligence-vit-fgvc/blob/main/README.md) describes additional Wikimedia training data. Overlap with our stills cannot be excluded. This study uses our own detector crop, 1.18 times the longer side of its box, square, preserving aspect with replicated edges. It differs from the default whole-image preprocessing. We normalize the result using the supplied means and standard deviations. Sum probabilities across the eight 737 variants, A318–A321 and A330 variants separately. All other labels compete individually. Require 0.50 mass and a 0.20 lead for release. These scores do not have verified probability calibration. Large families have a pooling advantage.

Timing includes the crop, normalization, forward pass and grouping on three CPU threads, including cold inference. Detector, disk and model loading are excluded. Some of this run coincided with an Unreal C++ build. Timings are indicative, with no accelerator benchmark. None of these variants is enabled in the live viewer.

## Additional photos

Save original files, without resizing, under `Wet` in the private evaluation folder. The boxes are coarse manual estimates at a reference width of 640 pixels. The scripts resize and transform local crops for analysis only. No original files or derivative imagery are distributed. No endorsement is implied.

| Local file | Original and creator | License | Visible conditions |
|---|---|---|---|
| wet0.jpg | [JetBlue A320 breaking out](https://commons.wikimedia.org/wiki/File:Airbus_A320_%28JetBlue_Airways%29_Breaking_Out_%282555605344%29.jpg) by John Murphy | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) | Poor visibility and bright approach lights |
| wet1.jpg | [T-way 737-800](https://commons.wikimedia.org/wiki/File:T-way_air_Boeing_737-8Q8_HL8294_20180916_150042.jpg) by LERK | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Wet ramp |
| wet7.jpg | [American 737-800 at Tampa](https://commons.wikimedia.org/wiki/File:American_Airlines_N928AN_wet_landing_at_Tampa_International_Airport.jpg) by Andrew Heneen | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Wet runway and spray |

For the original videos see [four passes](REAL_PASSES.md) and the [earlier source ledger](FOOTAGE.md). For local reproduction, use the verified original files, the `supported` replay JSONL and stats for each video and the [CPU detector](COCO_CPU.md) as `cpu88.onnx`. Place config.json, preprocessor_config.json and model.safetensors from the revision linked above in `Wet/fgvc`. Each file is hash checked before use. The local run used torch 2.8.0+cpu, transformers 4.56.1 and safetensors 0.6.2 in addition to the existing replay dependencies. Use fresh output paths.

```powershell
$d = "Results/Recognition/weather/Sprint3"
$env:OPENBLAS_NUM_THREADS = "1"
$env:HF_HUB_OFFLINE = "1"
python -B -m airwatch.review_eval "$d" "$d/Wet/direct"
python -B -m airwatch.airport_transfer "$d" "$d/Wet/transfer"
python -B -m unittest airwatch.test_airframe_review
```

## Learning a small classifier from other locations

We fitted a regularized linear model on either grayscale gradient histograms (HOG) or the frozen grayscale transformer's final class token plus average patch token. The fit uses manually verified detections in other recordings. Each of the three groups (737, A320 family, other aircraft) has equal weight. Within a group every training video has equal weight. The training fold alone sets the center of the normalized features. We used ridge penalty 0.1, then compared three score margins. A margin of 0.10 is used below. These margins have no probability interpretation.

Portland recordings are kept together, as are the two taxi clips. Every other recording has a separate location group. Stills never participate in fitting. The second-stage training excludes the test group. This does not establish independence from the original pretraining data. The only Airbus examples for the Bucharest fold come from Portland, and conversely for Portland. Unknown-class tests below include A330, C172 and C182. The classifier can only release one of the two jet families. A confident jet decision on any of those three types is wrong.

| Data | Located | Gradient correct / wrong / withheld | Transformer correct / wrong / withheld |
|---|---:|---:|---:|
| Four recordings, including sunset | 45 | 6 / 2 / 37 | 24 / 10 / 11 |
| Sunset subset | 7 | 3 / 1 / 3 | 0 / 3 / 4 |
| Three photos | 3 | 0 / 0 / 3 | 3 / 0 / 0 |
| Portland A320neo and Canberra 737 | 16 | 9 / 3 / 4 | 0 / 12 / 4 |
| Other aircraft | 28 | 0 / 18 / 10 | 0 / 10 / 18 |

The transformer released five labels on the 12 unmatched proposals. Gradients released one. Median feature extraction time on 104 boxes was 0.97 ms for HOG and 635 ms for the transformer. These exclude the linear classifier, detector and decode. At margin 0.25 the transformer correctly released two of the three photos and withheld one. This is promising for offline review of a wet runway, but three stills cannot establish performance in rain. The poor Portland result also rules out using this fit as a live classifier.

[Cross-location comparison](metrics/pulse/airport_transfer.csv) · [Local fit](../airwatch/airport_transfer.py)

## Temporal checks

The [causal replay](../airwatch/gradient_replay.py) used cached detections at every third frame across 5,442 samples. It verified source hashes, presentation times and sparse hit status. This run kept detection fixed. It measured only the extra work per aircraft crop. On each recording the median time for extracting the gradients, classifying and checking history was between 1.00 and 1.45 ms. The HOG crop retains the middle half of the square before shrinking to 128 × 64. Steep banks and edge crops can lose relevant detail.

Require a current margin above 0.10. The recent rule also requires three agreeing winners including at least two above threshold among the last five samples within 0.65 seconds. The strict version needs all five winners and four above threshold. A missing detection, time gap above 0.35 seconds or consecutive IoU below 0.35 clears the history. The current answer is never copied from a missing frame.

| Rule | Sunset correct / wrong / withheld | All 61 located A320 or 737 correct / wrong / withheld | Wrong jet on 28 other aircraft | Labels on 12 unmatched boxes |
|---|---:|---:|---:|---:|
| Single | 3 / 1 / 3 | 15 / 5 / 41 | 18 | 1 |
| Recent | 2 / 0 / 5 | 13 / 3 / 45 | 16 | 0 |
| Strict | 1 / 0 / 6 | 10 / 3 / 48 | 12 | 0 |

[Per-clip results](metrics/pulse/gradient_replay.csv). Recent agreement removed the one wrong sunset call. It sacrificed one correct call as well. Persistent confusion on the A330 and C182 shows why stable labels alone cannot resolve the problem.


## Check the gradient result against the silhouette

We added a second check using the existing two silhouette models and short-baseline motion residual. It accepts a jet family only if the silhouette's top choice maps to the same family as the gradient decision. A missing silhouette, another family or an absent detection produces no label. This is a veto on the first classifier. The inputs share one box and the two decisions can fail together. The extra check was developed after seeing the earlier errors.

| With silhouette agreement | Sunset correct / wrong / withheld | All 61 jet checks correct / wrong / withheld | Wrong jet on 28 other aircraft | Labels on 12 unmatched boxes |
|---|---:|---:|---:|---:|
| Single | 3 / 0 / 4 | 10 / 1 / 50 | 0 | 0 |
| Recent | 2 / 0 / 5 | 8 / 1 / 52 | 0 | 0 |
| Strict | 1 / 0 / 6 | 6 / 1 / 54 | 0 | 0 |

[Counts](metrics/pulse/shape_check.csv) · [Implementation](../airwatch/shape_check.py). With the single-frame gradient decision plus the silhouette check, 10 of 11 releases matched the family, but only 10 of 61 located target-family aircraft frames were correctly labeled. The remaining wrong release was on the Portland 737. These counts do not establish field precision. This stage needs video history and could not be scored on individual weather photos. The live tower still uses its existing tracker.

To reproduce, continue from the transfer directory above. Use the [Guarded 811](REAL_PASSES.md) silhouette weights locally. The preparation step regenerates missing primary proposal streams from the original videos, the CPU model and verified motion fallback. Existing local streams are reused. Use a clean evaluation folder for a fresh detector run. The second study samples the silhouette only at the specified checks, while its motion history is updated causally from all preceding video samples.

```powershell
python -B -m airwatch.gradient_replay "$d" "$d/Wet/transfer" "$d/Wet/recent" --prepare
python -B -m airwatch.shape_check "$d" "$d/Wet/recent" "$d/Wet/shape"
```

The next test needs new rainy and backlit videos from different locations with multiple liveries per family. Freeze these rules before collecting labels. Report coverage, unknown-aircraft false releases and observation delay for each independent pass. A separate synchronized camera and ADS-B evaluation is required for spatial claims.
