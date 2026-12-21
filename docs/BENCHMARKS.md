# MicaPlex camera performance

The [camera records](metrics/camera_records.json) describe 43 simulated camera configurations in 13 recordings. Their relative video and metadata paths resolve from the extracted `Results/Overnight/Review` folder. The [reel inventory](metrics/reel_inventory.csv) covers 67 H.264 reels and 88,551 decoded frames. The [chapter comparison](metrics/chapter_proof.csv) matched 8,296 decoded frames in Rooftop, FineGate, SquareArray and Conditions to the original live recordings. This checks assembly fidelity. Physical validation requires a separate rooftop recording.

Live capture rates include rendering, sensor processing, transfer and recording on this PC after tile loading. Each test ran at normal simulation speed. A six-camera update delivers all six sensors together. Measurements exclude monitor refresh.

The final capture log identified Unreal Engine 5.6.1, a Direct3D 12 SM5 renderer on an NVIDIA GeForce RTX 4060 Laptop GPU, an Intel Core i5-13450HX CPU and about 16 GB of system memory on Windows 11. The studio presets and recorded benchmark settings can differ. Use the [recording arguments](metrics/capture_presets.json) to compare matching runs.

The 30 fps videos reuse the latest complete frame when necessary. Age measures time from capture to receipt. The 95th percentile shows the age at or below which 95% of samples arrived. Each setting used one pass unless noted.

## [Runway at 1280 × 720](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0)

37.78 updates/s across 5 takes, 70.5 ms pooled frame age at p95 and 0 held frames out of 2705 (0.00%).

| Subject or lens | Field | Sensor | Updates/s | Age p95 | Holds | Longest run of holds |
|---|---:|---:|---:|---:|---:|---:|
| A320neo | 4.5° | 1280 × 720 | 40.64 | 66.3 ms | 0 / 541 | 0 |
| B739 | 8° | 1280 × 720 | 35.92 | 71.5 ms | 0 / 541 | 0 |
| C172P | 5° | 1280 × 720 | 37.59 | 69.5 ms | 0 / 541 | 0 |
| DA42 | 6° | 1280 × 720 | 37.90 | 68.4 ms | 0 / 541 | 0 |
| DA62 | 9.5° | 1280 × 720 | 36.83 | 71.5 ms | 0 / 541 | 0 |

Across this group the receiver missed 0 publication numbers. The renderer reported 0 GPU skips.

## [Runway at 1536 × 864](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0)

35.78 updates/s across 2 takes, 76.5 ms pooled frame age at p95 and 4 held frames out of 1082 (0.37%).

| Subject or lens | Field | Sensor | Updates/s | Age p95 | Holds | Longest run of holds |
|---|---:|---:|---:|---:|---:|---:|
| A320neo | 4.5° | 1536 × 864 | 37.90 | 71.7 ms | 4 / 541 | 4 |
| B739 | 8° | 1536 × 864 | 33.66 | 77.4 ms | 0 / 541 | 0 |

Across this group the receiver missed 5 publication numbers. The renderer reported 0 GPU skips.

During the A320neo take, a 154.6 ms gap between received exposures began 0.026 s into the take. It spanned 5 missing source frames.

## [Six simultaneous views](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0)

28.56 updates/s across 6 takes, 93.1 ms pooled frame age at p95 and 180 held frames out of 2706 (6.65%).

| Subject or lens | Field | Sensor | Updates/s | Age p95 | Holds | Longest run of holds |
|---|---:|---:|---:|---:|---:|---:|
| Equisolid | 190° | 768 × 768 | 25.74 | 85.0 ms | 64 / 451 | 1 |
| Equidistant | 145° | 768 × 768 | 28.46 | 77.8 ms | 30 / 451 | 1 |
| Equidistant | 175° | 768 × 576 | 29.46 | 94.8 ms | 19 / 451 | 1 |
| Rectilinear | 108° | 768 × 432 | 29.64 | 91.5 ms | 32 / 451 | 1 |
| Equidistant | 210° | 768 × 768 | 28.64 | 94.7 ms | 24 / 451 | 1 |
| Stereographic | 180° | 768 × 768 | 29.42 | 72.1 ms | 11 / 451 | 1 |

Across this group the receiver missed 0 publication numbers. The renderer reported 0 GPU skips.

## How to read the comparisons

The lens angle uses the configured sensor fit. The six-view clips change tilt and sensor format along with projection. The measurements describe the complete configurations. The short 737 pass is a different trajectory from the runway sequence.

Source gaps count missing publication numbers. GPU skips count render opportunities without a published camera frame. Video holds are counted separately, including repeats caused by uneven frame spacing.

[Per-run data](metrics/roof_metrics.csv) · [Live preview timing](PreviewTiming.png) · [Camera gallery](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) · [Geometric coverage](metrics/array_coverage.csv) · [Projected aircraft spans](metrics/array_scale.csv) · [Simulated camera poses and intrinsics](metrics/camera_records.json)

Camera location, lens response, atmospheric settings, aircraft appearance and surface finishes still need a matched physical recording for validation. Geometry checks do not measure recognition accuracy.
