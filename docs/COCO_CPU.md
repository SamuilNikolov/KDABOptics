# Running the generic aircraft detector on a laptop CPU

[Complete seven-video replay with decoding, motion and queue estimates](HYBRID_REPLAY.md)

On 88 manually reviewed frames, the two-thread CPU variant averaged **25.9 ms per RGB image** with 37.0 ms at the 95th percentile. It located 40 of 76 targets at IoU ≥0.50 and a detector score of at least 0.50. The 12 negative frames contained two false proposals. These measurements exclude decoding, temporal processing and camera I/O. The slower frames exceed a 30 fps frame interval.

The [original study](COCO_AIR.md) provides the model source and the [video ledger](FOOTAGE.md) gives the authors, licenses and annotation limits. The model detects a generic airplane. It cannot establish the aircraft's subtype or verify its position.

## Export and agreement

The [local exporter](../airwatch/coco_cpu.py) runs the existing verified TorchVision network with one 320 × 320 tensor. Its ONNX graph decodes fixed anchors and keeps the airplane softmax score using all class logits. Native-coordinate scaling and overlap suppression are external to the graph. Other class outputs are discarded, so the generic evaluator cannot reproduce a crowded scene where other classes consume the detector's global 300-box limit.

A [paired replay](../airwatch/coco_compare.py) alternated the order of PyTorch and ONNX Runtime calls over the same decoded frames. The models used one CPU inference thread each. The comparison includes all surviving airplane proposals, in score order, up to the existing three-box cap. It includes input preparation and box filtering. In both color modes proposal counts agreed and no score crossed 0.10, 0.25 or 0.50. Maximum deviations over the replay were 0.0011 native pixel per coordinate and 0.0000022 in score.

| Input | PyTorch mean / p95, ms | ONNX Runtime mean / p95, ms |
|---|---:|---:|
| RGB | 162.3 / 194.7 | 52.0 / 65.5 |
| Grayscale | 164.2 / 222.9 | 43.8 / 49.9 |

[Paired timings and errors](metrics/pulse/cpu88_timing.csv). These observations are conditional on the local CPU, concurrent research workload, 88 frames and tested preprocessing. This is a comparison of the complete detector implementations, including the class-specific output reduction.

## Input and thread comparison

The [second replay](../airwatch/coco_speed.py) rotated four configurations on the same RGB frames. Float converts the original image to float32 before resizing. Packed resizes the byte image first, then converts and normalizes. This saves memory traffic and introduces pixel rounding. With a single top proposal at 0.50, all four variants agreed on 46 nonempty and 42 empty frames. Where present, top boxes overlapped the one-thread float baseline at IoU ≥0.50 and the manual hit counts agreed. This does not imply exact pixel or score equality for the packed variant.

| Input | Threads | Input mean, ms | Total mean, ms | Median, ms | p95, ms |
|---|---:|---:|---:|---:|---:|
| Float | 1 | 16.30 | 51.01 | 50.75 | 68.37 |
| Packed | 1 | 2.30 | 37.32 | 35.50 | 47.06 |
| Float | 2 | 16.49 | 40.16 | 40.17 | 60.89 |
| Packed | 2 | 2.22 | 25.87 | 24.62 | 36.97 |

[Timing details](metrics/pulse/speed88_timing.csv) · [Per-clip accuracy](metrics/pulse/speed88.csv). Thread count applies only to the inference session. No machine settings changed.

## Small aircraft and motion fallback

If the leading generic proposal is below the score cutoff, take at most one proposal from the already computed motion replay. Supported requires evidence from the previous sample. Pan uses the strongest residual after camera-motion compensation. The detector, annotations and comparison replays use matching native frame indices. The motion method sees frames preceding each anchor and receives no reference coordinates.

| Input at 0.50 | Fallback | Located / 76 | Unmatched on positives | Negative boxes / 12 checks | Levec hits / 11 |
|---|---|---:|---:|---:|---:|
| RGB | None | 40 | 4 | 2 | 0 |
| RGB | Supported | 44 | 7 | 2 | 4 |
| RGB | Pan | 45 | 12 | 3 | 5 |
| Gray | None | 38 | 5 | 2 | 0 |
| Gray | Supported | 42 | 8 | 2 | 4 |
| Gray | Pan | 43 | 13 | 3 | 5 |

[All fallback conditions](metrics/pulse/cpu88.csv). The additional matches all came from a single small-aircraft video. The change did not solve the Canberra approach. Fallback used saved outputs here, so the detector-only latency measurements cannot be applied to this combination.

## Reproduction

Use the [same optional research environment](COCO_AIR.md#speed-and-reproduction) plus ONNX, ONNX Runtime and a local copy of the verified weights. Supply each original video and its Primary, Supported and Pan replays and stats. The export uses opset 17 and a fixed batch of one. Keep the generated model and all footage under ignored local results.

```powershell
$d = 'Results/footage'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.coco_compare "$d" "$d/cpu88" --until $until
python -B -m airwatch.coco_speed "$d" "$d/cpu88.onnx" "$d/speed88" --until $until
python -B -m unittest airwatch.test_coco_cpu airwatch.test_coco_speed
```

Both commands expect a fresh output prefix. No model weights or video are bundled.
