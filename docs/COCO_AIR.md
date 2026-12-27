# Generic airplane detector on real video

[CPU acceleration and motion fallback results](COCO_CPU.md)

A pretrained [TorchVision SSDLite320 MobileNetV3 Large](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.detection.ssdlite320_mobilenet_v3_large.html) localized **40 of 76** reviewed aircraft at a 0.50 score cutoff, including **15 of 24 taxiing C182s**. The earlier [supported motion and outline rule](FOOTAGE.md#support-from-earlier-frames) localized 14 of the same 76 targets and none of the taxi samples. The generic network also produced two proposals on 12 reviewed negative frames, where the supported rule produced none. It missed every small Levec target.

This is a single-frame localization study on repeated views of six aircraft and a separate negative clip. No local training or aircraft subtype signal enters the detector. A hit means that a generic airplane box has IoU ≥0.50 with a manually estimated visible extent. It gives no subtype, calibrated distance or ADS-B verification. All seven clips are development material. Their source authors, licenses, hashes and sampling notes are in the [source ledger](FOOTAGE.md#media-and-attribution) and [Canberra entry](FOOTAGE.md#new-airport-check-at-canberra).

## Results

[All 288 aggregate rows](metrics/pulse/coco_air.csv) · [Evaluator](../airwatch/coco_air.py). The unmatched column counts extra or misplaced boxes on the 76 target frames. A different visible aircraft can contribute to it. Negative boxes use only the 12 Accra anchors.

| Input | Minimum score | Box limit | Located / 76 | Unmatched | Negative boxes |
|---|---:|---:|---:|---:|---:|
| Whole frame, RGB | 0.10 | 1 | 44 | 18 | 10 |
| Whole frame, RGB | 0.25 | 1 | 43 | 11 | 5 |
| Whole frame, RGB | 0.50 | 1 | 40 | 4 | 2 |
| Whole frame, gray | 0.25 | 1 | 45 | 14 | 5 |
| Whole frame, gray | 0.50 | 1 | 38 | 5 | 2 |
| Frame and tiles, RGB | 0.50 | 1 | 40 | 22 | 6 |
| Frame and tiles, gray | 0.50 | 1 | 39 | 23 | 9 |
| Whole frame, RGB | 0.50 | 3 | 41 | 10 | 2 |
| Frame and tiles, RGB | 0.50 | 3 | 52 | 91 | 8 |

For the RGB whole-frame rule with one box at 0.50, the targets located were 0/11 Levec C172, 15/15 Portland A320neo, 9/11 Portland A330, 7/9 and 8/15 C182, and 1/15 Canberra 737. Grayscale at 0.50 found 0, 15, 8, 6, 8 and 1 respectively. Grayscale removes hue while retaining brightness and livery patterns. These checks do not establish livery invariance.

For tiled inference, add overlapping 640-pixel crops where the frame exceeds 640 pixels. Include the full frame, project each crop box back to native coordinates, and suppress overlaps at IoU 0.45 before capping at one or three proposals. Whole-frame inference alone scored more precisely at the one-box operating point. With three boxes, the extra recall came with many unmatched proposals. A useful next step is a causal choice between motion and whole-frame proposals, with a specific check for persistent false positives.

## Speed and reproduction

With one CPU inference thread and a concurrent simulation, mean processing time over the 88 sampled frames was 173.7 ms RGB and 171.2 ms gray. With tiles it rose to 813.6 and 790.7 ms. These times include input preparation, detector execution and box merging, excluding decoding, model initialization and scoring. They are measured once per input mode, then reused across limits and cutoffs. Do not sum repeated timing cells. The whole-frame baseline is too slow for a 30 fps camera on this configuration.

Use the optional CPU study environment with PyTorch 2.8.0, TorchVision 0.23.0, OpenCV and NumPy. Use the original WebM files under their aliases, with the earlier Primary replay stats in the same local directory. A separate local model file is required. Download the [COCO V1 checkpoint](https://download.pytorch.org/models/ssdlite320_mobilenet_v3_large_coco-a79551df.pth) named by the [TorchVision implementation](https://github.com/pytorch/vision/blob/main/torchvision/models/detection/ssdlite.py) as `ssdlite.pth`. The evaluator checks the full SHA-256 against the local study copy and uses weights-only loading. Neither checkpoint nor recordings are distributed here.

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.coco_air Results/footage Results/airplane.csv --until $until
python -B -m unittest airwatch.test_coco_air airwatch.test_canberra
```

Use a fresh output file. Original decoded frame indices select evaluation samples. Neither box coordinates nor target type enter the detector. The thresholds are development comparisons and have not been calibrated for a deployment.
