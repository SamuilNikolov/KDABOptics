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
