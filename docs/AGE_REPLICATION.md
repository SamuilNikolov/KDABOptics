# Camera timing replication at 1 Hz

The [mixed error study](JOINT_FAULTS.md) asks what happens when a real displacement accompanies the timing change.

**The recovery result repeated.** On 179 eligible clean recovery pairs, the changing-acceleration fit with dense bearings reached 74.86% balanced accuracy versus 65.64% for constant acceleration fitted to velocities. The paired gain was 9.22 percentage points (SE 2.30). The [original comparison](AGE_TRANSFER.md) gained 11.21 points. These tests use fresh timing draws on the same synthetic camera clips.

The useful result for a live testbed is that **one linked bearing per accepted report was enough to recover a similar result**. In the flexible fit, sparse bearings reached 76.54%. Dense minus sparse was −1.68 points (SE 1.30). This does not establish equivalence. It does show why frame count alone is a weak explanation for the earlier gain.

[Replication table](metrics/pulse/replication.csv) · [Sparse replay audit](metrics/pulse/sparse_audit.csv) · [Classification and metre accuracy](metrics/pulse/classification.csv) · [Fitted parameters](metrics/pulse/classifier.json)

## Frozen comparison

We fixed the physical comparisons in [commit ca26daf](https://github.com/SamuilNikolov/KDABOptics/commit/ca26dafdf36fdbddf1bd7fa5cb07f2e54055a3f7) before scoring replication. The table uses the first camera decision. Each row starts with 1,080 histories per cause. A pair qualifies when **both** the older-state and spatial histories produce a verified post-switch camera response of the expected sign. The balanced accuracy gives equal weight to recognizing a spatial change and rejecting an age change.

| Condition | Eligible | Velocity, constant | Sparse, constant | Sparse, flexible | Dense, flexible | Dense, reduced weight | Sparse, raised weight |
|---|---:|---:|---:|---:|---:|---:|---:|
| Age begins | 317 | 64.7% | 65.6% | 62.6% | 64.0% | 62.9% | 64.2% |
| Age clears | 179 | 65.6% | 70.7% | 76.5% | 74.9% | 76.0% | 74.9% |
| Drift, age begins | 276 | 61.1% | 60.5% | 61.2% | 61.1% | 60.7% | 62.1% |
| Drift, age clears | 151 | 62.9% | 67.5% | 74.5% | 74.2% | 74.2% | 73.8% |
| Loss, age begins | 249 | 63.3% | 63.3% | 60.0% | 61.0% | 60.6% | 61.6% |
| Loss, age clears | 129 | 63.6% | 67.1% | 72.5% | 71.7% | 72.5% | 71.7% |
| Jitter, age begins | 201 | 60.2% | 61.9% | 61.4% | 62.2% | 62.2% | 63.2% |
| Jitter, age clears | 124 | 63.7% | 69.0% | 72.6% | 72.2% | 72.2% | 72.2% |

Reduced and raised weight match total scalar optical precision across sampling densities while retaining the flexible model. In clean recovery, 373 individual response histories across the three arms supplied 3,167 sparse samples or 16,889 dense samples. Raising the sparse weight and using the original dense weight produced identical balanced accuracy there. All four flexible camera variants beat the constant velocity-based fit on recovery. The same improvement did not appear consistently at onset.

**What happened outside the eligible subset?** Across all 1,080 clean recovery opportunities, the dense flexible fit called 32 age cases spatial, versus 64 with the constant acceleration velocity fit. It retained 121 spatial responses with correct direction, verified association, no premature response and a silent ordinary control, versus 122. The main benefit was rejecting misleading responses. It did not increase the number of retained spatial changes. Steady straight-line motion and position-only age remain fundamentally ambiguous.

## Learning when to retain an estimate

Each paired simulation shares an API, state noise, delivery times and camera observations. One arm changes the age of position and velocity together. The other introduces the same instantaneous along-track shortfall with current velocity. An ordinary arm has no imposed state change. The API delay changes independently. The [protocol](AGE_TRANSFER.md) specifies the drift, loss and jitter stresses.

We trained separate models for the **observed** first sign. The 54 development seeds supplied 1,034 backward and 668 forward pairs of response rows, including the first and +3.5 s estimates. The inputs are physical fit differences and their interactions with measured motion strength and acceleration disagreement. No aircraft name, position label, imposed direction, arm identifier, absolute time or paired score enters prediction. Training and calibration use 14 recordings from different aircraft families than the ten evaluation clips.

* The reference chooses the constant fit with sparse rays for a negative first estimate and the flexible fit with dense rays for a positive one.
* Motion fits regularized logistic regression using report-based scores after initial optical detection. Fusion adds bearing-based scores. Contrast uses a regularized covariance estimate informed by matched differences. Boost fits 32 shallow logistic trees.
* Nominal requires a positive score. Screen and strict use separate empirical 95th and 98th percentile cutoffs. Each of 504 calibration histories contributes its maximum nonnegative age or ordinary-control score across both directions, all four conditions and both horizons. This procedure does not equalize false rates on new footage.

Before scoring the final set we chose fusion with the screen cutoff for the main learned comparison. The table pools four conditions at the first decision. Each direction has **4,320 spatial trials and 4,320 age trials**, using the same 108 seeds across conditions. Counts are not independent. Standard errors cluster the full set of clips and conditions within each seed.

| Direction | Screen rule | Age called spatial | Correct spatial responses | Also within 5 m |
|---|---|---:|---:|---:|
| Onset | Reference | 31 | 216 | 118 |
| Onset | Motion | 47 | 295 | 162 |
| Onset | Fusion | 47 | 309 | 168 |
| Recovery | Reference | 2 | 59 | 33 |
| Recovery | Motion | 16 | 108 | 68 |
| Recovery | Fusion | 23 | 244 | 152 |

For recovery, fusion retained 84 more accurate responses than motion (+1.94 points, paired SE 0.42), with seven more age errors (+0.16 points, SE 0.18). For onset, it retained six more (+0.14 points, SE 0.15), with the same age error count. The screen rule suppressed all 11 ordinary responses for fusion. The ordinary arm is shared between directions and must be counted once.

Coverage is still low. Before classification, 616 onset and 375 recovery responses met the 5 m criterion. Fusion with the screen cutoff retained only 168 and 152 of those. With the nominal cutoff it retained 364 and 251 but also called 265 and 100 age cases spatial. Do not infer operational reliability from conditional accuracy or from zero observed ordinary errors.

The metre target is the signed change in the imposed along-track shortfall across the two emission epochs bracketing the switch. It can differ from the later shortfall under acceleration. We reconstruct it only for scoring, after prediction. The classifier leaves the estimate itself unchanged. A 5 m success must retain its original and revised direction, be within 5 m of this target and satisfy the verified spatial criteria above. The full CSV includes outcomes at +3.5 s, disagreement counts, controls, all thresholds and paired uncertainty.

## Online computation

```powershell
python -m airwatch.twin_stream --demo diamond combined --age-fit
```

The optional diagnostic reconstructs the unoriented sight line from the stored velocity direction and its projection onto the image plane. The angular projector is unchanged if the line is reversed. An exactly broadside view can make this reconstruction ambiguous, in which case the diagnostic abstains. This avoids replaying the video. The existing detector and signed distance are unchanged.

The output includes the candidate lag change in seconds, the number of bearings and two continuous fit margins. Positive values favor current velocity with a spatial residual. Negative values favor a clock explanation. These are cost differences, not probabilities or a claim of spoofing. Even the bundled combined example produces a small negative flexible margin at the first decision despite an imposed spatial change. The learned classifier is evaluated offline and is not enabled by this flag.

All 3,395 first responses and 3,395 later revisions reproduced the sparse replay preferences. The largest absolute margin difference was below 1.5 × 10⁻¹². On the development laptop, computing both margins from an existing first response took a median 0.74 ms and p95 0.87 ms. This measurement excludes frame generation, detection, association, disk input, network delays and waiting for reports.

## Reproduction

First generate the local replication tapes with the [recorded protocol](AGE_TRANSFER.md#planned-independent-timing-check). Keep per-event evidence and imagery local. Use fresh output names and a deadline within ten hours. The classifiers fit and calibrate on separate splits.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
foreach ($part in 'fit','tune','replicate') {
    python -m airwatch.age_evidence_cache "$r/Replication" "$r/Cadence836" "$r/evidence_$part.gz" --split $part --until $until
}
python -m airwatch.age_classifier_fit $r "$r/classifier.json"
python -m airwatch.age_classifier_results $r "$r/Cadence836" "$r/classifier.json" "$r/classification.csv" --until $until
python -m airwatch.age_sparse_audit $r "$r/sparse_audit.csv" --until $until
python -m unittest airwatch.test_age_classifier airwatch.test_age_sparse airwatch.test_twin_stream
```
