# Optical experiments · first synthetic baseline

[Runtime and measurement conventions](RECOGNITION.md) · [CSV results](metrics/airwatch)

All results are from simulated data on a Windows development laptop. No real rooftop video, live ADS-B receiver, paid training service or Mac benchmark was used. The local detector, foreground extractor and type models were trained here. The only pretrained comparison uses a verified ImageNet MobileNetV3 Small. All optimization uses local-only targets. Existing hybrid recordings were replayed for evaluation. No hybrid pixels entered the training set.

## How much information is in the paint?

The working default extracts foreground from luminance and motion, then sends only the filled, centered binary silhouette to the type classifier. The classifier never receives the original crop. Equal-luminance colour swaps are identical at input. A livery can still change contrast and the estimated boundary. The test below measures that residual effect.

For this test only, train on 801 departure crops and evaluate 839 landing crops from ten other recordings. Ground-truth crops are fixed across paint variants. Mesh triangles are projected with a depth buffer at four times crop resolution in each dimension. A geometric mask selects the upper aft surfaces, approximating the visible tail. The crop test alters their luminance and approximates the change in motion residual. These are controlled perturbations, not full physically rendered repaints. The detector and crop acquisition are outside this test.

| Tail or surface treatment | Type decisions | Correct | Decided on both versions | Type switches | Changes between answer and abstention |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 752 | 683 | 752 | 0 | 0 |
| Dark tail | 736 | 669 | 717 | 1 | 54 |
| Bright tail | 717 | 650 | 708 | 0 | 53 |
| Mid-gray tail | 722 | 653 | 713 | 1 | 48 |
| Pure red's grayscale value | 739 | 668 | 720 | 4 | 51 |
| Uniform airframe | 660 | 658 | 609 | 26 | 194 |

The original A320neo produced 150 correct calls out of 151 decisions across 168 samples. At red-equivalent brightness the same 168 samples gave 139 correct calls out of 144 decisions. Four of the 140 mutually accepted A320neo predictions changed and 15 samples changed acceptance. The B739 had zero switches in 143 mutually accepted red-equivalent pairs. The DA62 accounted for 65 of the 69 original errors across all types. Clips have repeated observations of the same vehicle. These counts are correlated and must not be treated as independent flight trials.

The geometry-only ridge baseline changed 249 of 839 single-frame answers on the dark-tail test. Fitting the same representation to paired predicted masks with an explicit within-view variance penalty lowered the count to 143. The small CNN trained on those paired outlines gave 700 correct single-frame outputs on the original 839 samples. Trailing 1.2 s consensus and abstention give the table above. The thresholds were chosen during development. Review [geometry ridge](metrics/airwatch/paint.csv), [paired ridge](metrics/airwatch/invariance.csv), [outline CNN](metrics/airwatch/outline.csv) and [temporal decisions](metrics/airwatch/outline_tracks.csv).

## Which strategy transfers?

A separate closed-set experiment uses centered, width-normalized simulated crops. Hold out one maneuver, or hold out an entire rendering treatment. Each fold covers all five classes. The same flight paths recur across treatments. The rendering split tests appearance transfer only. Class-balanced accuracy is averaged across seeds 703, 704 and 705 for the trained networks. Fixed feature baselines are deterministic. The matched column uses 1,800 independently generated clear and scattered-sky crops for fitting and 900 overcast crops for evaluation. Each of 540 matched exposures contains all five types, with one common width, aspect, pitch and roll, placed in randomly permuted slots. There is no temporal pooling in that column.

| Single-frame classification | Landing held out | Departure held out | Surface held out | Original treatment held out | Matched overcast |
| --- | ---: | ---: | ---: | ---: | ---: |
| Background strips only, HOG | 58.7% | 53.8% | 51.7% | 50.3% | 20.3% |
| HOG + ridge | 93.1% | 85.0% | 79.9% | 73.1% | 96.0% |
| Frozen ImageNet + ridge | 64.5% | 68.1% | 52.3% | 57.1% | 90.3% |
| Fine-tuned ImageNet + ridge | 69.3% | 74.0% | 54.3% | 57.2% | 97.8% |
| Local high-pass grayscale CNN | 94.0% | 80.7% | 98.4% | 98.0% | 99.8% |
| Local CNN with motion | 94.6% | 81.4% | 99.2% | 94.3% | n/a |
| Local CNN with augmentation | 89.8% | 82.2% | 87.4% | 76.5% | 99.6% |

The background control masks the central 72 columns. High scores from the remaining strips indicate shortcut learning is possible. The background score falls near the five-way chance rate in the matched experiment. The aircraft meshes, paint, gear and rendering pipeline are still shared across splits. The high matched-crop accuracies do not measure detection in a full image. The stricter binary classifier was selected for its limited access to nuisance cues.

The transfer experiment freezes the MobileNet prefix and caches its features. It updates the last three blocks with a temporary linear head for five epochs while keeping batch statistics fixed. It then fits the same regularized classifier used on the frozen features. The local classifiers use ten epochs, high-pass grayscale and optional motion, horizontal flips, noise, polarity changes and channel dropout. The augmented matched run uses a blank motion channel. All methods see the same 96 × 56 source patches. MobileNet internally resizes to a padded 144 square. The CSV includes single-frame and trailing-history predictions, per-class recall, row-major confusion matrices in C172P, DA42, DA62, A320neo, B739 order, and timing under concurrent workstation load. Fit times exclude shared preprocessing. See [split results](metrics/airwatch/study.csv) and [matched results](metrics/airwatch/matched.csv).

## What happens when the tracker must find the aircraft?

The deployment detector used 39,565 training examples from all 20 local clips, including 18,409 negatives. The final foreground and outline models also used both maneuvers. The evaluation recordings are different renders of familiar trajectories. They are development results. The M6 views influenced the size veto, so these numbers are not a blind test. Only the designated target is scored, using nearest center within a quarter of its projected image width on fully visible exposures. Other tracks can be real secondary aircraft, as in the C172P pass with a taxiing DA62. No all-traffic precision claim is made.

| Group | Visible | Found | Visual type correct / called | With centerline veto correct / called | End-to-end correct / visible |
| --- | ---: | ---: | ---: | ---: | ---: |
| M6 rooftop, 5 clips | 2,705 | 2,664 | 1,906 / 2,335 | 1,882 / 1,882 | 69.6% |
| M4 weather, 5 clips | 2,683 | 1,795 | 961 / 1,460 | 961 / 1,190 | 35.8% |
| M7 finer jet views, 2 clips | 1,078 | 1,065 | 673 / 872 | 673 / 673 | 62.4% |

Each group has a different mix of types, weather, resolution and views. These are not controlled weather comparisons. M4 is the 944 × 531 left panel of an encoded multi-view film. The rainy DA42 was found in 102 of 539 exposures with zero correct type calls. The A320neo also failed type identification there. Normalizing the M4 sweep to 1280 pixels recovered targets but increased wrong calls, so it remains opt-in. M6 only called the B739 on 168 of 541 frames after the size check. [Full detail](metrics/airwatch/runway.csv) · [Resampling comparison](metrics/airwatch/normalized.csv).

On a separate ten-pass A4 check sampled every third frame, the grayscale detector alone correctly named 1,475 of 1,810 target frames. The optional HOG jet check named 1,483 frames and got 1,471 right. Those two methods can use paint brightness. [Appearance results](metrics/airwatch/appearance.csv).

### Geometry and reports

M6 median and 95th percentile bearing errors were 0.0062° and 0.0227° on 2,664 matched observations. With a known runway, 1,914 conditional 3D estimates had median and 95th percentile distance errors of 0.81 m and 3.92 m. Absolute height errors were 0.071 m and 0.662 m. The 1,813 speed estimates had errors of 0.98 m/s and 2.07 m/s. These are optimistic because the runway, lens and simulated trajectory share a coordinate system. Speed is withheld for span-only range. Without a surveyed roof, reliable timestamps and an independent altitude datum, these numbers should not be extrapolated to a real airport.

M6 median absolute heading, pitch and roll errors were 1.16°, 0.92° and 0.41°. Runway trials contain little bank. A separate randomized attitude experiment compared HOG regression with constant training medians on the matched overcast crops. Mean absolute aspect, pitch and roll errors went from 7.24°, 2.74° and 6.14° to 2.29°, 1.29° and 1.25°. This last experiment is diagnostic only. [Attitude results](metrics/airwatch/attitude.csv).

The six-eye R5 sweep matched the target's visual extent within 1° in 2,380 of 2,526 exposures. It produced 307 additional track observations. The simulator's bottom reference point differs from the angular center of the body. Both residuals are reported in [wide results](metrics/airwatch/wide.csv).

[Report replay](metrics/airwatch/challenge.csv) holds optical outputs fixed and changes a synthetic 5 Hz report after six seconds. Nine of twelve clips detected a 25 m lateral shift. No nominal clip triggered an angular alarm. A 150 m displacement along the sightline produced zero angular alarms, illustrating the depth ambiguity. The four-second missing interval was recognized in the nine acquired cases. Bracket interpolation can place an affected frame before the nominal change. The bracket column records the earliest available report endpoint. It excludes actual transport, buffering and compute. No real alert latency is claimed.

### Compute

On Windows CPU, an eight-patch ONNX batch took 0.256 ms median and 0.313 ms p95 with ONNX Runtime versus 0.615 ms and 0.721 ms in OpenCV. The two agreed on all 80 synthetic top classes with maximum output deviation below 0.000003. M6 full vision compute medians were 4.34–7.56 ms per exposure and p95 values were 5.44–9.36 ms. This excludes capture, decode, report buffering and drawing. [Backend measurements](metrics/airwatch/backends.csv). Re-run on the target Mac before choosing Core ML.

## Reproduce

Install the [runtime dependencies](RECOGNITION.md) and, for training, the repository requirements and `airwatch/training.txt`. Check out the simulation assets. Run from the root. All generated files go under `Results/Recognition` or the existing `Results/Overnight` capture tree. Keep published measurements separate from reruns. The capture commands require the prepared Windows Unreal project and distinct unused output directories. Leave out `--render` to rebuild examples from existing local captures. No streamed tiles are requested for training.

```sh
python -m airwatch.collect --render
python -m airwatch.collect --render --surface
python -m airwatch.train --epochs 15 --surface
python -m airwatch.crops
python -m airwatch.study
python -m airwatch.paired --name aligned
python -m airwatch.study --paired aligned
python -m airwatch.attitude --paired aligned
python -m airwatch.masks
python -m airwatch.segment
python -m airwatch.paint
python -m airwatch.invariance
python -m airwatch.paint --invariant
python -m airwatch.shape_train
python -m airwatch.paint --outline
python -m airwatch.segment --all
python -m airwatch.invariance --all
python -m airwatch.shape_train --all
```

Use `--local-only` on the study commands to skip the official ImageNet download. The first full matched capture returned an Unreal RenderCore error during shutdown after all three blocks were written. Shape, class count, slot order, matched pose, width and nonempty crops were checked. A subsequent shorter three-weather capture with a readback drain exited normally. Regenerate and verify before using these results in a publication.

Deployment uses the bundled models beside the source. Training writes candidates to the results directory and leaves bundled files untouched. The deployment filenames correspond to detail.onnx, mask.onnx, outline.onnx and invariant.npy renamed to shape.npy. The optional appearance head hog.npy comes from `airwatch.refine --fit`. Tests use the bundled models. Preserve them when comparing against a newly trained candidate.

```sh
python -m airwatch.score --groups M6 M4 M7 --stride 1 --centerline --save --name checked
python -m airwatch.challenge --name checked
python -m airwatch.review --name checked
python -m airwatch.score --groups M4 M7 --normalize --stride 1 --centerline --name normalized
python -m airwatch.score --groups A4_departure1 A4_landing1 --method jet-hog --backend opencv --stride 3 --save --name appearance
python -m airwatch.refine --fit --name appearance
python -m airwatch.wide --stride 1
```

The scorer uses the known camera presets to supply the runway only when requested. Remove `--centerline` to assess the independent span-only estimate. Next independent validation should hold out actual airframes and liveries, vary traffic paths and lighting independently, and include negative footage, adverse weather, mixed traffic and real synchronized roof imagery. Freeze settings before that evaluation.
