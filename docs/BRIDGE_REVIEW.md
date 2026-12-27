# Can later camera observations clarify an earlier discrepancy?

The [sequential study](REVIEW_WATCH.md) measures false confirmations over all four looks and tests what changes when velocity and position have different sampling times.

**Waiting six seconds helped detect some large backward shifts.** Under balanced synthetic delays up to 4.8 s, the fused review increased supported detections from 666 to 962 per 10,800 backward histories. False backward confirmations increased from 2 to 7 per 10,800 controls. Under extreme delays, they increased from 245 to 409. A second look can amplify an error as well as correct one.

[Decisions](metrics/pulse/bridge_review.csv) · [Paired changes](metrics/pulse/bridge_review_pairs.csv) · [Amount estimates](metrics/pulse/bridge_review_amounts.csv) · [Available evidence](metrics/pulse/bridge_review_availability.csv) · [Model](metrics/pulse/bridge_review.json)

## Try a local replay

```powershell
python -m airwatch.bridge_review_stream --demo -160 --delay 2.8
python -m airwatch.bridge_review_stream --demo -160 --delay 2.8 --method optical
python -m airwatch.bridge_review_stream --demo 0 --delay 6
```

In the first example the initial comparison at 8.2 s is released at 8.64 s. It remains unresolved at +1.5 and +3.5 s. At +6 s the fused model accepts the earlier backward discrepancy. The estimate of −170.50 m refers to the **original report**. On this same case the updated neural estimate is −125.07 m and the updated robust regression estimate is −198.48 m. They are exposed as diagnostic alternatives because they sometimes make the amount estimate worse.

Use `--events file.jsonl --id ID` for a local [short episode](API_HIDDEN.md). A record has separate comparison, evidence cutoff and decision clocks. A revision is emitted on the first available processing tick after its cutoff. Only observations released by the cutoff may contribute. Truncated inputs can leave deadlines pending. The caller can also supply explicit clock ticks to `Review.advance`. No result is retrospectively inserted into the original decision stream.

## Which new observations help?

These are **alternative decisions at a given deadline**. The rates below do not measure the probability of ever alerting if all deadlines are used together. The [previous definitions and panels](BRIDGE_DELAY.md) apply. Supported detections require a verified backward position error exceeding 10 m, the initially backward arm and a completely silent raw paired control. We show one-per-thousand calibration targets unless specified. A target is not a performance guarantee.

| Balanced test after six seconds | False controls | Verified | Supported | Supported within 5 m |
|---|---:|---:|---:|---:|
| Original motion classifier | 2 | 1,229 | 666 | 129 |
| Refit with original observations | 4 | 1,370 | 743 | 144 |
| Add follow-up schedule only | 8 | 1,458 | 794 | 150 |
| Add reported motion | 12 | 1,537 | 850 | 157 |
| Add optical residuals | 5 | 1,824 | 1,031 | 186 |
| Fuse both | 7 | 1,667 | 962 | 179 |

The optical variant uses the change in the observed bearing residual relative to the reported position, its uncertainty and viewing geometry. Both inputs matter in that residual. The motion variant uses no new optical residuals, although the initial candidate and subsequent link availability still require the camera. Fusion adds contrasts between the two, including the later ray transported back to the first comparison. This study does not evaluate camera-free detection.

Against the initial classifier, six-second fusion added 355 supported detections and lost 59 on the same histories, a net gain of 2.74 percentage points (SE 0.20). Against a matched refit using only initial evidence, the gain was 2.03 points (0.15). Against motion updates alone it was 1.04 points (0.23). Against optical updates alone it lost 0.64 points (0.17). On extreme delays, fusion had 168 fewer false confirmations than optical updates alone and one more supported detection. The preferred rule depends on delay and the cost of a false call.

Of the 962 supported detections with fusion, 610 involved shifts of 160–210 m and 286 involved shifts of 110–160 m. Just 66 were in the 60–110 m band. None of the 2,700 smaller shifts passed the strict support condition, though 19 were verified. This remains a major limitation.

### Timing sensitivity

Each cell shows **false controls / supported detections**. Each count has a separate denominator of 10,800.

| Timing | Original | Fused +1.5 s | Fused +3.5 s | Fused +6 s |
|---|---:|---:|---:|---:|
| Uniform to 2.8 s | 0 / 773 | 0 / 979 | 0 / 951 | 0 / 1,275 |
| Mostly short with long tail | 0 / 457 | 0 / 621 | 0 / 616 | 0 / 875 |
| Balanced to 4.8 s | 2 / 666 | 7 / 750 | 3 / 739 | 7 / 962 |
| Extreme 4.8–6 s | 245 / 169 | 430 / 189 | 277 / 200 | 409 / 264 |

At +3.5 s on the extreme panel, fusion removed 313 false controls relative to the matched refit but still produced 32 more than the original classifier. The more permissive five-per-thousand target at +6 s gave 54 false controls and 1,365 supported detections on the balanced test. The same choice gave 1,293 and 371 under extreme delay.

### Amount estimation

For the decision comparison, all variants retain the same earlier pooled point whenever a call passes. The separate amount experiment tests two updated regressors over **all** first backward candidates. The neural amount head learns only from verified backward examples, while Huber regression also learns to shrink false calls.

On 8,214 balanced first candidates, the six-second neural estimate reduced mean absolute error from 58.11 m for the matched refit to 51.38 m (paired improvement 6.73 m, SE 0.48). The gain over reported motion alone was just 0.08 m (0.19). Huber error fell from 44.84 to 43.74 m, still slightly worse than the original Huber fit at 43.63 m. The neural improvement also came with fewer supported estimates within 5 m, from 314 to 298 before withholding. The new networks do not beat every [earlier estimator](BRIDGE_DELAY.md).

## What the models could see

We reuse four held panels from the previous study. These are exploratory comparisons on fixed synthetic footage. Each horizon gets its own fit and calibration using the same disjoint development seeds as before. All five refits use identical training rows, initial weights, optimizer and feature dimensions at a given horizon. Unavailable inputs are zeroed. Schedule-only features include the count and first, last and mean elapsed comparison times. The matched refit sees only original features. This separates new observations from a change in the training population. There were 6,223, 8,336 and 8,342 eligible training examples respectively.

Review stops at a failed link, reset, invalid projection, turn beyond the alignment gate, comparison gap outside 0.25–3.25 seconds or seven new samples. Only differences in local release times are used for deadline selection. Neither absolute clock, injected onset, clip identifier nor later truth enters the predictors. No update preserves the initial score, threshold and amounts. Each updated score is calibrated individually on the full calibration population including fallback scores. The original interval must still resolve backward. Paired standard errors use ten blocks of twelve timing seeds with clips, conditions and arms intact. They omit retraining and new-site variability.

On the balanced panel 5,758, 7,891 and 7,903 of the 8,214 candidates had usable updates by the three deadlines. At six seconds, 1,593 had a displacement at the last comparison differing from the initial value by more than a metre. Scoring against that later position would change the question. For the batch study we advance the clock after an episode ends, using only the recorded observations and no new evidence.

## Reproduction

Use the [delay study archives](BRIDGE_DELAY.md) and fresh output names. The sequential check loads the published models.

```powershell
$d = "Results/Recognition/weather/Forward10"
python -m airwatch.bridge_review "$d" "$d/bridge_review.json"
python -m airwatch.bridge_review_results "$d" "$d/bridge_review.csv" "$d/bridge_review_pairs.csv" "$d/bridge_review_amounts.csv" "$d/bridge_review_availability.csv" --model "$d/bridge_review.json"
python -m airwatch.bridge_review_check "$d"
python -m unittest airwatch.test_bridge_follow
```

Fitting and calibration took 22 seconds wall time on 27 December 2026 UTC (05:35:26–05:35:48). Evaluation took 30 seconds (05:38:42–05:39:12) using the existing synthetic histories of at most 16 simulated seconds each.

The sequential check shifted the clock, cycled through methods and budgets, and replayed all 760 initial backward candidates from the first four balanced and extreme seeds. Across 2,280 deadlines, 2,003 had new evidence. Timing, counts and decisions matched batch evaluation. Maximum numerical difference was under 0.00001. CPU p95 per linked input call was 2.78 ms on the balanced subset and 3.01 ms on the extreme subset. These figures exclude the final clock flush, rendering, association, recognition and I/O.
