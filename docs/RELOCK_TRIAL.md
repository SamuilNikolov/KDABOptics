# A seemingly successful restart that tracked the wrong features

**Checking every extra measurement exposed four bad pairs that a once-per-second sample missed.** On a real A330 arrival, three consecutive consistent pairs recovered a correct track for nine images. After a later gap the same rule tracked the wing and fuselage for four images. Only the first recovery was visible on the regular scoring grid. Automatic restart remains disabled.

[Regular checks](metrics/relock_trial.csv) · [Targeted visual review](metrics/relock_review.csv) · [Earlier departure](INTAKE_SPACING.md) · [Source and license](FOOTAGE.md#media-and-attribution)

## Transfer check on one recording

The one-second timeout came from a 737 departure. Keep that rule fixed for this A330-300 arrival. Both videos come from the same airport and contributor. This source was already known from detector development. The optical experiment requires manual template initialization and a fixed search region. It measures image-feature retention. It does not validate automatic aircraft acquisition, world position, UTC alignment, speed, altitude or agreement with ADS-B.

Use two 42-pixel square intake templates from the first image. Exclude that image from scoring. Apply the original two-template matcher and ambiguity rules at eleven scales every third frame. Record presentation times without assuming a frame rate. For the masked replay, withhold the same readings from 15.0 s inclusive to 16.5 s exclusive. Both replays use the same aircraft.

1. **Direct** releases every accepted candidate.
2. **Timeout** stops after a gap longer than one second. It requires a fresh initialization to resume.
3. **Restart** waits for three consecutive candidates after a gap. Each step must be no longer than 0.16 s. Separation may change by up to 10% and each center may move by up to 25% of the previous separation. Emit on the third candidate without filling earlier frames. This checks agreement among new observations only.

| Replay | Rule | Released / 259 | Gap withheld | Restarts | Within tolerance / 25 | Wrong / 25 | Withheld / 25 |
|---|---|---:|---:|---:|---:|---:|---:|
| Natural | Direct | 141 | 0 | 0 | 13 | 1 | 11 |
| Natural | Timeout | 114 | 27 | 0 | 11 | 0 | 14 |
| Natural | Restart | 127 | 14 | 2 | 12 | 0 | 13 |
| Masked | Direct | 126 | 0 | 0 | 11 | 1 | 13 |
| Masked | Timeout | 49 | 77 | 0 | 4 | 0 | 21 |
| Masked | Restart | 110 | 16 | 3 | 10 | 0 | 15 |

Before extracting candidates, mark approximate intake centers on unmarked images every 30 frames. The larger center error must be at most 12% of manual intake spacing. Sensitivity checks at 6% and 18% gave the same counts. These are approximate, single-reviewer marks. All methods withheld the five marked partial views. The table's scheduling columns apply to the full sequence and repeat across visibility groups in the CSV. Only the check counts subdivide by visibility.

## Review between regular samples

Review marked images for **every** natural release added by restarting, each additional restart after masking, and any failed natural direct check. This union contains 15 distinct images. Nine of 13 additional natural releases visibly placed both circles on the two intakes. The remaining four came from one wrong restart. They fell between marked checks. The extra start forced by masking was visually correct. The direct failure also missed the intakes.

The review categories overlap. The four failures are one event. These judgments concern feature identity, separately from the pixel tolerance. The targeted review cannot estimate the error rate of all 259 opportunities. Agreement over three images can repeat the same mistake. The next guard should compare the new separation against the last good observation across the gap.

## Local reproduction

Use the verified [Delta source](FOOTAGE.md#media-and-attribution) by PDX Aviation - HD(ish) Plane Spotting, CC BY 3.0. Source frames, templates, manual labels and local outputs stay private. Re-marking can change the measured errors. The source digest, template locations and sampling interval are fixed in [the extractor](../airwatch/relock_trial.py).

```powershell
python -B -m airwatch.relock_trial Results/delta.webm Results/marks.csv Results/relock.sqlite Results/relock_trial.csv
python -B -m airwatch.relock_review Results/relock.sqlite Results/delta.webm Results/review.jpg
python -B -m airwatch.relock_review Results/relock.sqlite Results/verdicts.csv Results/relock_review.csv
python -B -m airwatch.check_relock
python -B -m unittest airwatch.test_relock_trial
```

Create `marks.csv` with `frame,x1,y1,x2,y2,visibility` in decoded 1920 by 1080 pixels, left intake first, frames 300 through 1050 inclusive at stride 30. Use clear, partial or unscorable with numeric placeholders for the last category. For the review sheet, record one `frame,verdict` row per distinct marked image, with both, wrong or uncertain. The script verifies the exact set. The version 1 database retains source, label and code digests, per-frame proposals, scores, reasons, timestamps and outcomes keyed by frame, replay and method. A local sidecar records the review subsets and input digests. Never use manual check coordinates to choose candidates.
