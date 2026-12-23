# Airwatch · KDAB visual research

For the latest integrity work, start with [quantifying a position discrepancy](DISPLACEMENT.md) and [the downstream report checker](INTEGRITY.md). The original angular gate below is preserved as a baseline.

See [rain and aircraft shape experiments](WEATHER_RESEARCH.md) for candidate models, paint controls and full-rate evaluation. Recheck earlier type metrics with the float32 input fix described there.

This branch adds a small research instrument for the simulated MicaPlex rooftop. It separates the optical estimate from the position report being checked. A reported location never chooses where to search, which aircraft to name or how far away it is.

**Scope.** Daytime, fixed calibration and moving traffic. The detail model covers the five simulated exterior meshes C172P, DA42, DA62, A320neo and B739. DA62 is the project's DA52 proxy. There is one mesh per label. A closed-set guess cannot establish a registration, a real-world aircraft variant or whether a discrepancy is malicious. Do not use this experiment for navigation, separation or safety decisions.

## Try a recording

Run from the repository root in a virtual environment with Python 3.13. Use the arm64 build of Python on Apple Silicon. The visual runtime needs neither PyTorch nor Unreal installed. Recording new footage requires the Windows simulation workstation described in [setup](SETUP.md).

```sh
python -m pip install -r airwatch/requirements.txt
python -m unittest airwatch.test_airwatch
python -m airwatch.benchmark
python -m airwatch.run --recording Results/Overnight/M6_roof_B739/00_B739_departure --limit 60
```

A recording directory needs Live.mp4, trial.json, film.json and timestamps.csv. Preserve the campaign directory above it. For the six-eye R5 films the layout comes from [camera records](metrics/camera_records.json). The M4 reader uses the resized left detail view only. Credit bars and display gutters are excluded from the sensor aperture. Duplicated exposures are skipped. Use the original capture folder, since a stitched showcase video has no single calibration.

### Live inputs

For phone recordings, see the [MicaPlex field checklist](PHONE_PILOT.md). Use `--source rectified.mov --calibration field.json --exposures exposures.csv` to preserve measured per-frame times, including gaps. This option replaces `--start` and nominal frame spacing. A complete replay checks the decoded count against the timeline.

- Windows simulation with an existing stream started with `-OpticsStream` and no truth channel. Use `python -m airwatch.run --pid 1234 --eye 0` for a detail camera, or `--ring` for six overlapping search cameras. The process must already be running. `--clock poses` requires the coherent group timestamp for externally controlled aircraft. The subscriber is read-only.
- A native camera can be opened with `--source 0 --calibration camera.json`. For a constant-rate file pass its path and `--start` in report seconds. The example [8° lens](../airwatch/micaplex_8deg.json) belongs to one simulated 1280 × 720 aperture. Real hardware needs its own intrinsics, surveyed optical centre, boresight, distortion and synchronized exposure times. A webcam arrival timestamp is only an approximation.
- Calibration uses the existing project convention. ENU vectors are metres east, north and up relative to [the KDAB origin](../sitegeo.py). Rows forward, right and up form the camera basis. The principal point in pixels refers to the full square sensor before the centered active-height crop. The detail path expects a rectilinear field no greater than 22°. Ring mode uses the delivered lens laws for each eye.
- Use `--output new.jsonl` for structured observations. Existing files are protected against replacement. A track ID is local to its calibration epoch. A changed lens, weather epoch, replay discontinuity or timestamp gap resets tracking. The engine reports compute time separately from decoding, transport and waiting for reports.
- Compare independent reports with `--reports path.jsonl` or `--report-port 49108` for read-only UDP on 127.0.0.1. One JSON object per line or datagram. Use seconds in the same clock as the video, degrees longitude and latitude, and **WGS84 ellipsoid height in metres**. A pressure altitude cannot be substituted. No receiver credentials or radio transmission are involved.

```json
{"id":"sim01","t":455.6,"lon":-81.06,"lat":29.18,"h":-17.2}
```

The default comparison clock is scene time. `--clock capture` uses the recorder clock. The UDP reader buffers observations for 250 ms by default, configurable with `--delay`. Supply strictly increasing samples per ID. Use exact or bracketed positions only. The default maximum bracket is 0.5 s. For slower sources, explicitly set an appropriate gap and latency budget. No extrapolation is performed. A 1 Hz source needs special attention to both settings and clock alignment.

## Measurement model

1. A stationary-camera sweep compares two earlier exposures against the present one. The detail stage samples several native-resolution scales at local motion maxima, applies a fixed-batch convolutional network, merges nearby proposals and takes a second look. Hungarian assignment uses predicted displacement and scale. The ring instead requires compatible angular motion in at least two eyes. It emits a bearing and angular rate. Birds, moving trees, weather and vehicle motion are possible confounders. Static aircraft can be missed.
2. Detail detections use high-pass luminance and temporal differences. The separate silhouette stage estimates foreground, thresholds it to one bit, fills enclosed holes and centers the largest plausible component. The type head receives normalized occupancy from that binary contour. It has no access to paint values, actor names, report positions, camera identity or time. Contrast can still affect detection, centering and segmentation. The optional appearance baselines intentionally remove this protection.
3. Each accepted image anchor yields a calibrated ray. Heading uses bearing plus the predicted aspect for near-frontal passes. Pitch and roll are experimental regressions. Speed over ground and course are separate from heading. Metric position uses either a frontal wingspan assumption or an explicitly supplied `--runway 07L` or `07R` horizontal centerline constraint. The latter also permits a robust 2.5 s velocity fit after at least 1.25 s of usable samples. It fails for turns, taxiways, offset approaches or near-parallel geometry. For an unknown route omit the constraint. A bearing cannot determine distance by itself. The two jet meshes share a nominal 35.8 m wingspan and can support a common-scale estimate with unresolved subtype. Approximate MSL uses the existing local geoid constant.
4. The report comparator starts with angular assignment in a presumed trustworthy interval. It rejects close alternatives and fixes a track-to-report association after four consistent matches. Three consecutive residuals above 0.16° for detail or 1.6° for search trigger an angular discrepancy. These are research settings, not calibrated alert limits. Loss of evidence is explicit. A report moving along the same sightline can evade angular comparison. Separate horizontal and height residuals are conditional on geometry. The optional triangulation helper rejects poor parallax. A 12 cm ring radius is insufficient for reliable long-range stereo.

### Which identity is displayed?

The default `--method silhouette` uses the paired outline CNN. `--method ridge` uses a paired linear classifier on the same binary occupancy. `--method cnn` tests the original multitask network. `--method jet-hog` adds a grayscale gradient check on apparent jet tracks. These last two methods can exploit differences in paint brightness. The gradient experiment can be run separately with `python -m airwatch.refine --fit --name runway` on saved CNN observations. Its classifier has a different crop and training procedure from the HOG benchmark in the research study.

For silhouette tracks, the output requires a valid current foreground, at least four mask estimates in the trailing 1.2 seconds, at least five detections in the track, width of at least 60 native pixels, a leading score of 0.39 and a lead of 0.18. The values in `model_scores` are experimental scores. They are not calibrated probabilities. Ridge scores may be signed. The optional jet gradient margin is reported separately.

When a runway is specified, `visual_model` preserves the image-only decision. The system estimates apparent span from the ray and the assumed centerline, taking the median of the last 0.8 seconds. With four or more usable samples, a size mismatch above 25% vetoes a silhouette label. For the two twins a competing span closer by over one quarter of their 1.05 m difference also vetoes it. That rule was developed after inspecting M6. It cannot nominate a replacement. The final `model` can therefore be null even when `visual_model` is set. Never use this constraint on a general view of a taxiway or a turning aircraft. The run-level flag applies to all detected tracks.

## Hardware

The default `auto` backend selects ONNX Runtime CPU when installed and otherwise OpenCV. The packaged classifiers need no network access.

The default CPU provider uses two inference threads, a reusable batch of eight 2 × 56 × 96 patches and disabled spinning. `--backend opencv` runs the same ONNX detector without ONNX Runtime. `--backend coreml` requests static shapes and ML Program on supported Macs. Choose it only after comparing local timings and output deviations from `python -m airwatch.benchmark`. Provider availability does not prove every operator ran on the Neural Engine. The small per-track models use OpenCV on CPU. CUDA requires a separately installed compatible ONNX Runtime build. Timing here excludes decoding unless explicitly stated.

## Research references

[MobileNetV3](https://arxiv.org/abs/1905.02244) motivates the small transfer baseline. The optional study downloads [TorchVision's ImageNet-1K weights](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.mobilenet_v3_small.html), verifies the full SHA-256 and uses weights-only loading. They are excluded from the repository. [SAHI](https://arxiv.org/abs/2202.06934) motivates preserving small targets at native resolution. [ByteTrack](https://arxiv.org/abs/2110.06864) motivates comparing weak and strong detections over time. The implementation here uses a motion sweep and custom assignment. [Core ML execution options](https://onnxruntime.ai/docs/execution-providers/CoreML-ExecutionProvider.html) inform the Mac configuration.

[FGVC-Aircraft](https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft/) is a potential external fine-grained benchmark, subject to its use terms and label coverage. It was not used for these results. A future landmark experiment could test [OpenCV PnP](https://docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html) with surveyed keypoints and reprojection gates. No production pose claim is justified without independently calibrated flights.
