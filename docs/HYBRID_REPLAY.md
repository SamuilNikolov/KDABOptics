# Complete CPU replay on seven real recordings

**With both branches running on every third frame, the pipeline processed 2,844 samples in 230.4 seconds, or 12.3 samples/s.** Motion analysis averaged 49.0 ms per sample, the generic detector 24.3 ms, and decoding and preparation for the frame 7.7 ms. Sampling every third frame corresponds to about 8–10 samples/s for these files. This is not a full-rate 30 fps or multi-camera throughput result.

[Per-clip aggregate table](metrics/pulse/hybrid2844.csv) · [Replay](../airwatch/coco_replay.py) · [Detector export](COCO_CPU.md) · [Source and license ledger](FOOTAGE.md)

## What was measured

Use the packed RGB detector with two CPU inference threads and take its highest scoring airplane proposal when the score reaches 0.50. Always advance the causal motion branch with one OpenCV thread. When the generic detector abstains, take the motion proposal only with support from the preceding sample. Both histories start empty per recording. No ground truth, timing reports or type labels are supplied to inference.

The timing covers decoding skipped and sampled frames, inference and the fallback branch, including samples without detections. It excludes video hashing, timestamp extraction, model creation, verification and output writing. Timings are repeated on the three comparison rows for a clip. Count each clip once. Counts across every frame are proposal counts, not identified aircraft.

| Recording | Samples | Mean work, ms | p95 work, ms | Simulated p95 lag, ms | Lag over 250 ms |
|---|---:|---:|---:|---:|---:|
| Levec C172 | 679 | 61.3 | 75.1 | 76.1 | 0 |
| Portland A320neo | 588 | 84.6 | 98.0 | 103.7 | 0 |
| Portland A330 | 598 | 83.4 | 101.9 | 108.8 | 0 |
| Taxi CVE | 79 | 77.5 | 96.3 | 96.3 | 0 |
| Taxi EKO | 139 | 87.8 | 103.2 | 123.8 | 0 |
| Canberra 737 | 389 | 87.9 | 104.2 | 144.2 | 0 |
| Accra window | 372 | 98.3 | 115.9 | 415.4 | 52 |

Lag is simulated from the original presentation times and measured work per sample. A single consumer starts on an empty queue. Subtract the next interarrival time from outstanding work, floor at zero and add the current processing time. The resulting delay includes queueing and execution. The portrait Accra clip produced all 52 samples above 250 ms. Sustained short overloads matter even when mean throughput looks sufficient. This calculation omits sensor, network, display and other live acquisition delays.

## Detection checks

| Branch | Full-clip proposals | Located / 76 | Missed | Unmatched target-frame boxes | Boxes on 12 negative frames |
|---|---:|---:|---:|---:|---:|
| Generic | 1,306 | 40 | 36 | 4 | 2 |
| Supported motion | 736 | 14 | 62 | 9 | 0 |
| Combined | 1,518 | 44 | 32 | 7 | 2 |

All 2,844 supported-motion outputs matched the previous replays. Generic and combined sparse scores reproduced the [earlier fallback comparison](COCO_CPU.md#small-aircraft-and-motion-fallback). The seven clips contain 76 manually reviewed targets and 12 negative samples. These are correlated development checks. They have no synchronized ADS-B truth. Frame timing here must not be treated as the actual latency of a rooftop clock.

## Reproduce

Run after the [local export and fallback replays](COCO_CPU.md#reproduction). The output path must be fresh.

```powershell
$d = 'Results/footage'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.coco_replay "$d" "$d/cpu88.onnx" "$d/hybrid2844.csv" --until $until
python -B -m unittest airwatch.test_coco_replay
```

## Deferred motion check

A [separate replay](../airwatch/coco_lazy.py) kept the previous three decoded samples. When the detector abstained, it calculated the current proposal and, only if needed, the prior one from the buffered frames. This needs no future frames. It compared each used fallback with the stored reference after processing. The per-clip direct counts, total proposals and sparse scores agreed with the full version.

[Deferred results](metrics/pulse/lazy2844.csv). Motion proposal calls fell from 2,844 to 1,558. Total processing time in this separate run was 161.0 s versus 230.4 s before. **Queueing got worse.** The number of samples with simulated lag above 250 ms increased from 52 to 604. The Accra clip alone had 368, with p95 lag around 9.0 s. The runs had different concurrent CPU loads. The measured difference cannot be attributed entirely to scheduling. Repeatedly rebuilding motion context and occasional stalls can overwhelm a consumer even when overall throughput improves.

This test leaves both strategies experimental. Use a maximum queue age with explicit dropped-frame accounting before considering field use. A throughput mean is insufficient evidence of a latency bound.

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.coco_lazy Results/footage Results/footage/cpu88.onnx Results/lazy2844.csv --until $until
python -B -m unittest airwatch.test_coco_lazy
```

## Real-video type check

The [diagnostic](../airwatch/optical_demo.py) pairs the hybrid proposal with a separate Guarded 811 type output on the same source frame. It requires identical presentation times and a box intersection over union of at least 0.50. Multiple overlapping labels must agree. A miss or abstention never inherits a previous label. Accra is portrait and has no type stream. The [ledger](FOOTAGE.md) gives the source subjects and the limits of the human review. Reference labels enter scoring only.

Among **44 located targets on 76 positive checks**, just **one** carried a matched type estimate, an A320neo in Portland. Two of 12 negative checks had proposals. Across the full recordings the pairing retained 38 A320neo estimates in the Portland A320neo clip and two C172P estimates in Canberra. Visual review of the latter showed a Cessna label attached to the Boeing 737. These frames fall outside the 88 sparse checks. A high generic airplane score does not establish a correct type. Adjacent estimates on one aircraft are correlated. The A330 and C182 are outside the five-class vocabulary. Type releases cannot establish identity, range or an ADS-B discrepancy.

[Per-recording counts](metrics/pulse/optical_demo.csv). These are development diagnostics, including reused videos and selected examples. The local demonstration uses five excerpts with the original presentation times, plus two marked pauses. Its final summary covers all seven videos. No footage or per-frame data is included in this repository.

To reproduce the table, follow the [original replay instructions](FOOTAGE.md) for all seven supported streams and six landscape auto streams, including Canberra. Save the statistics and JSONL with the mode name as in the example. The auto profile must resolve to Guarded 811 with local weights. Use the [packed CPU export](COCO_CPU.md) for the generic detector.

```powershell
$d = 'Results/footage'
python -B -m airwatch.footage "$d/cbr.webm" "$d/cbr-auto.jsonl" --model auto |
    Set-Content -Encoding utf8 "$d/cbr-auto-stats.json"
python -B -m airwatch.optical_demo "$d" "$d/cpu88.onnx"
python -B -m unittest airwatch.test_optical_demo
```
