# How much does the first discrepancy depend on an earlier match?

A camera can see a displacement even after the report and the optical track have moved too far apart for a new association. The [example pass](EVIDENCE_PASS.md) retained an earlier match for eight seconds. Anchor872 asks which first responses would survive a time limit on that assumption, and how much evidence is lost if the association has to start from scratch.

## Inputs and interventions

Use the 24 synthetic development recordings from [Rapid859](RAPID_SCALE.md), 12 report draws per clip and one target feed. Other optical tracks can be present. The ten original conditions must exactly reproduce the Fast and Peak results on the unmodified observations. Six additional changes bring the lateral sweep to 5, 10, 15, 25, 50, 100, 250 and 500 m. The report error follows the instantaneous sideways unit vector, with sign alternating across draws. All conditions start at seven seconds. The estimator receives neither the onset nor the true aircraft identity.

Each comparison reuses the same image detections and track identifiers. Masking observations simulates a loss at the **association input**, without rerunning recognition or tracking. Each interval includes its start and excludes its end.

| Profile | Observations withheld | Purpose |
|---|---|---|
| Continuous | None | Recorded support |
| Brief | 6.8 to 7.2 s | Break the rolling mean while an identity may survive |
| Expired | 6 to 8 s | Exceed the 650 ms visual link timeout |
| Cold | 0 to 7 s | Acquire only after the report has changed |

The association requires four qualifying reports within the 0.35° angular gate. Competing correspondences are excluded. Once locked, the comparison can continue outside that gate. A unique observation is a current, uncontested in-gate match among available candidates. That label does not guarantee a correct identity.

## Evidence at the first response

The first two-vote response after onset is immutable. An unsupported response cannot be replaced by a later match. For each vote, take the report timestamp minus the last unique packet timestamp on its retained association. Use the greater of the two ages. A separate stricter age resets after every interruption of consecutive measurement support. At a zero budget both votes must be current unique matches. Missing ages fail every finite budget. These are sensitivity tests on the **same first response**, without rerunning the detector or changing the assignment.

The original verification checks reference identity at every measurement contributing to both votes. An additional audit covers all visible observations on that track from the earlier of the oldest anchor and the first contributing sample through the decision exposure. Unknown or wrong correspondence is recorded separately. There is no claim about continuity across missing frames. No reference labels or true positions enter tracking, estimation or thresholding.

A paired response requires the noisy baseline to have verified post-change measurements and no earlier or later response. This matches Rapid859 even for the mixed timing case. A signed response additionally requires the true rolling transverse vector to be at least 0.1 m and its dot product with the observed vector to be positive. Compare the same estimate separately with the rolling target and the instantaneous target. A two-second average can identify a large change well before it reaches the full displacement. This comparison does not estimate along-ray distance.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.anchor_campaign "$r" "$r/Anchor872" --until $until
python -m unittest airwatch.test_anchor_trial
```

The summary includes the age of each signed response when available, the number relying entirely on historical links across both rolling means, and the number whose two anchors predate the intervention. The age table counts all retained raw responses, including unknown and incorrect identities, as well as paired signed responses. An age limit may hide a disagreement without improving the underlying association.

```powershell
python -m airwatch.anchor_report "$r" "$r/Anchor872" --publish "$r/Anchor872Tables"
python -m airwatch.check_anchor
```

## Findings from 36,864 synthetic comparisons

The biggest failure was starting without a prior match. For a 25 m lateral step, Fast gave 288/288 paired signed responses with the original observations and 288/288 with the 400 ms interruption. With cold acquisition or an expired link, **zero of 288 windows in either group had verified post-change measurements**. The seven cold and six expired raw responses all included a wrong correspondence. At 100 m each of those groups had 12 raw responses, all with unknown correspondence. These cases cannot be counted as successful aircraft attribution.

Even with original observations, none of the 288 signed responses at 25 m had two current unique matches. In 193, both latest anchors preceded onset. In 97, neither rolling window contained any unique match. Limiting anchor age to 1, 2 or 4 seconds retained only 10, 183 or 194 signed responses. With the brief interruption a 2 s limit retained 132, falling to one when an unbroken chain was also required. Do not discard the optical discrepancy solely because the last match is old. Report the link history and withhold a firm identity where support is insufficient.

| Lateral step (m) | Signed / 288 | Median delay (s) | Median first magnitude (m) | Median error vs current vector (m) |
|---:|---:|---:|---:|---:|
| 5 | 2 | 3.75 | 12.32 | 8.40 |
| 10 | 126 | 4.76 | 13.31 | 4.23 |
| 15 | 282 | 2.27 | 14.82 | 2.69 |
| 25 | 288 | 1.48 | 19.19 | 6.42 |
| 50 | 288 | 0.86 | 23.40 | 26.77 |
| 100 | 276 | 0.47 | 29.88 | 70.30 |
| 250 | 276 | 0.27 | 49.31 | 200.81 |
| 500 | 276 | 0.27 | 98.83 | 401.21 |

Fast, original observations. Medians condition on signed first responses. At 500 m the corresponding median error against the rolling target was only 3.19 m. The earliest estimate mixes changed and unchanged samples. Quantifying a sustained displacement requires a later estimate. At 5 m the two rare responses also illustrate selection of unusually large errors. The 288 draws share only 24 clips.

[Aggregate and subgroup results](metrics/anchor_872/summary.csv) · [Age limits](metrics/anchor_872/budgets.csv) · [Checksums](metrics/anchor_872/manifest.json)
