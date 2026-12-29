# Why the tracker can drift without a restart

The [continuous screening replay](CONTINUOUS_PAIR.md) tests how much drift can be prevented during active tracking.

**A one-second timeout did not stop the matcher from measuring empty sky.** On a different real arrival, the frozen 1.25 scale gate rejected a wrong restart in the central window. But the full-frame search returned 50 wrong pairs without ever triggering a restart. Frequent false matches kept resetting the timer.

[All releases and failures](metrics/relock_transfer.csv) · [Original guard](PREGAP.md) · [Source and attribution](REAL_PASSES.md#media) · [Review tool](../airwatch/relock_inspect.py)

## Transfer to a dusk approach

Use the Birmingham 737 arrival by Ethan's Photography82, CC BY 3.0. This recording was used for earlier aircraft classification. It is separate from the two Portland recordings used to design the feature gate. No reference marks or detector outputs enter the tracker after manual initialization. The visible aircraft gets smaller and leaves the search region, and the footage later shows its rear. Weather, camera movement, zoom and lighting also change. This tests feature identity through loss of view. It does not supply an independent clock, pose or trajectory.

Initialize the two templates on one front view and exclude it from scoring. The templates are 34 pixels square. Compare a centered 1040 by 360 search area to the whole 1280 by 720 frame. Use the same matcher, ambiguity filter, one-second timeout and three-candidate restart. The frozen gate compares apparent spacing to the last issued spacing before a gap. Keep every other decoded image from the seed to the end. Check presentation times directly.

| Search area and natural replay | Issued / 387 | Both engines | Wrong pair | Uncertain | Restarts |
|---|---:|---:|---:|---:|---:|
| Central, direct | 140 | 66 | 70 | 4 | 0 |
| Central, timeout | 70 | 64 | 4 | 2 | 0 |
| Central, restart | 76 | 64 | 10 | 2 | 1 |
| Central, 1.25 gate | 70 | 64 | 4 | 2 | 0 |
| Whole, direct | 189 | 79 | 106 | 4 | 0 |
| Whole, timeout | 124 | 72 | 50 | 2 | 0 |
| Whole, restart | 124 | 72 | 50 | 2 | 0 |
| Whole, 1.25 gate | 124 | 72 | 50 | 2 | 0 |

The one natural restart in the central search was wrong. The scale check withheld six bad outputs from that episode. An imposed outage from 6.0 to 7.5 presentation seconds withheld 12 sample opportunities. Both search areas recovered a correct pair at the first gated restart. This is one forced event replayed twice. The central gate subsequently issued four wrong and two uncertain pairs, the whole-frame gate 50 wrong and two uncertain.

## How the review was counted

Inspect all 246 distinct proposals on 224 images in marked local crops, deduplicating identical coordinates only on the same image. Count both when the two rings visibly locate the two engines, including rear nacelles. Count wrong if either ring is on another feature, and uncertain if blur prevents identification. Eight distinct matches were on rear views. Rear and front matches should never be assumed to have the same apparent scale. These are visual judgments by one reviewer. There is no independent pixel-level annotation for unissued opportunities. This study cannot establish recall, physical range accuracy or generalization beyond the clip.

A threshold on the match score by itself has limitations. Among the whole-frame gated releases, confirmed pairs had scores as low as 0.772 and wrong pairs reached 0.782. The next experiment will check geometric continuity on every observation, including those within one second.

## Reproduce

```powershell
python -B -m airwatch.relock_transfer Results/bhx.webm Results/transfer.sqlite
python -B -m airwatch.relock_inspect Results/transfer.sqlite Results/bhx.webm Results/sheets
python -B -m airwatch.relock_inspect Results/transfer.sqlite Results/labels.csv Results/relock_transfer.csv
python -B -m unittest airwatch.test_relock_transfer
```

Use the verified [original source](REAL_PASSES.md#media) and fresh paths. Label each crop once in a local file with `item,verdict` columns and values both, wrong or uncertain. The review rejects incomplete and duplicate labels. The version 1 database records source and code digests, template coordinates, search bounds, OpenCV version and presentation times. Join observations to decisions by region and frame. Add scene and method for each decision. The local JSON sidecar links labels and crop numbers to all matching frame proposals. Media, labels and per-image records stay local. The public CSV includes every withheld category and the verdict on every restart.
