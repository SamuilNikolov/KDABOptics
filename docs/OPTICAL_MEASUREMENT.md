# From an image sequence to a target bearing

The measurement in Section III-B is the estimated image position of the aircraft model origin. A bounding box can move relative to this point as the aspect changes. Neither point need correspond to the position of a GNSS antenna. The [anchor comparison](PROJECTION_ANCHORS.md) evaluates both choices on identical observations.

## What entered the detector

Both profiles used the first camera at its native resolution of 1,280 × 720 pixels. The [camera replay](SINGLE_SCHEDULE.md) retained the original schedule of 26,247 exposures for each profile. The [configuration](../airwatch/tower.py) selects the basic search for Silhouette and the [extended search](../airwatch/reserve_protocol.py) for Guarded.

The [image search](../airwatch/images.py) waits for at least 180 ms of history. For each pixel it takes the smaller of two absolute differences from the current grayscale value. In the basic search the first comparison uses the image nearest 185 ms earlier. The second uses the oldest retained image, normally just over 560 ms earlier. Guarded starts with short delays and, once 1.2 s of history is available, uses the images nearest 600 and 1,200 ms earlier. With continuous 30 Hz sampling these long delays span 18 and 36 frame intervals. Guarded uses an additional temporal filter to rank candidate locations. Its detector receives the change image before that filter.

The [first pass](../airwatch/infer.py) considers at most five peaks, with nominal aircraft widths of 45, 64, 96, 144, 216 and 324 pixels for Guarded. Silhouette omits 45 pixels. A nominal width spans 64 pixels in the resampled 96 × 56 patch. Let G and D denote the grayscale and change patches. Define H by subtracting an 11 × 11 Gaussian blur of G with standard deviation 2.2 pixels. Both input channels use the same divisor, the larger of 3 and the population standard deviation of H. The channels are H and 0.55 D divided by that divisor and clipped separately to [−5, 5].

## What the network estimated

The [encoder](../airwatch/train.py) uses four 3 × 3 convolutional layers with stride two, 12, 18, 24 and 36 output channels, batch normalization and rectified linear activations. A fully connected layer has 96 hidden units. The [Guarded proposal network](../airwatch/weather_train.py) learns one foreground logit and nine regression outputs. The foreground logit minus log(5) occupies each of the five aircraft slots alongside a zero background logit. Summing the aircraft probabilities recovers the binary foreground probability. These slots carry no type distinction. Silhouette allows different logits for the five slots. Subsequent outline classification is a separate operation.

The recorded Guarded recipe specified 18 epochs, seed 811 and 4,860 cached examples from 50 clips. The training code uses binary cross entropy plus three times a smooth L1 loss on positive examples. The [training inventory](TRAINING_PHASE.md) establishes overlap in trajectory phase. It cannot certify which samples produced the archived weights.

For patch center **c**, nominal width w and the first four regression outputs **b** and **a** grouped in pairs, the decoded box center is **c** + w **b** / 8 and the anchor is **c** + w **a** / 6. The detector groups nearby estimates and rescans at 0.90 and 1.12 times the estimated width for up to four groups. A second-pass match contributes twice. Within each group, weights are proportional to the cube of the foreground probability. A retained group needs a leading probability above 0.65 and at least three entries after duplication.

## Track and anchor estimation

The [tracker](../airwatch/infer.py) uses minimum-cost assignment. The distance term divides the predicted center error by the last width, scaling the vertical component by 1.4 before taking the norm. The cost adds 0.35 times the absolute log width ratio. The distance limit is 0.28 + 1.5 Δt for elapsed time Δt in seconds. The absolute log ratio may not exceed 0.65. Starting a track requires a fused probability of at least 0.73. Ordinary output requires three observations and a detection at the current exposure. A gap of 350 ms expires the track.

Guarded can [search again](../airwatch/recheck.py) near up to two unmatched tracks with at least four observations. Each needs a recent ordinary detection. Recovered observations alone cannot sustain a track indefinitely. The predicted position places the search patches. It never substitutes for a measured anchor.

The [causal fit](../airwatch/geometry.py) uses observations within 220 ms of the latest exposure, including that exposure. Two straight lines share the same time origin and the same weights. For each observation let r be the Euclidean length of its initial two-coordinate residual in pixels. The multiplier is the smaller of 1 and max(10⁻⁶, 1.8 median(r)) / max(r, 10⁻⁸). The implementation multiplies both the design row and response by this factor, so its **square** weights the squared error in the second fit. The intercept gives the reported image point. Adjacent outputs can share six of seven observations at 30 Hz.

## Which decisions used type or report data?

The [selector](../airwatch/report_projection.py) counts track appearances in slots 0 through 59, including gaps in that two-second interval. The leading track must have at least 15 appearances and a strict lead. No target is substituted after a gap. The comparison uses the selected track from slot 60 onward. The reports enter later, when the analysis chooses exposures and projects positions.

On the original schedule, removing all type calls from the stored detections left the selected track and every retained image measurement unchanged in both profiles. Providing only track identifiers and slot numbers gave the same selections. Guarded selected a track in 40 of 55 recordings and retained 16,203 subsequent measurements. Silhouette selected a track in 40 and retained 16,182. These are counts of optical observations before report matching. This check isolates the selection rule. It cannot establish that the track depicts the intended aircraft or that changing the upstream detector would leave the observations intact.

## Reproduction

With the [project dependencies](../requirements.txt), run the [numerical examples](../airwatch/test_optical_measurement.py) from the repository root.

    python -B -m unittest airwatch.test_optical_measurement airwatch.test_single_replay airwatch.test_single_schedule airwatch.test_report_projection

The examples use constructed inputs and require no private files. They cover the two temporal baselines, channel normalization, decoding, assignment, joint fit and selection. These checks are separate from the manuscript checks that use only the Python standard library.

Rechecking the recorded profiles requires the original runtime, model files and completed private camera replay. The [archive check](../airwatch/optical_measurement.py) compares the configuration with the recorded manifest, inspects the two proposal graphs, verifies the 110 saved outputs, repeats selection with reduced inputs and reconciles the [published totals](metrics/single_replay.csv). It reads existing detections without rerunning inference on the recordings.

    python -B -m airwatch.optical_measurement <completed-replay-directory>

The manifest covers the recorded runtime, 21 source files and six model files. It does not cover every training dependency. The public aggregates alone cannot reproduce the individual selection comparisons.
