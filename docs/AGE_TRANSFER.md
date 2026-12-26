# Does camera motion help when stale data clears?

A 1 Hz feed can appear to jump backwards when its underlying position and velocity get older, or forwards when an old state becomes current again. We compared these two cases against genuine spatial changes of the same along-track size. The second case benefits most from the camera in this study.

**Combining a flexible velocity curve with more camera exposures raised balanced accuracy from 61.2% to 72.4% on eligible clean recovery pairs.** The gain over a constant acceleration fit was 11.21 percentage points (paired SE 2.32). Only 174 of 1,080 pairs qualified. When the state first became stale, the same change reduced balanced accuracy by 2.79 points (SE 1.55). We have kept the existing detection defaults.

[All exposure comparisons](metrics/pulse/density.csv) · [Timing and classification results](metrics/pulse/transfer.csv) · [Development weights](metrics/pulse/bridge.json) · [Original matched challenge](MATCHED_AGE.md)

The [independent timing replication](AGE_REPLICATION.md) confirmed the recovery improvement and found similar results using sparse bearings with the flexible model. It also reports the number of estimates retained within 5 m.

## Separating frame density from the motion model

All methods start with the same initial camera-supported response. The table gives first-decision balanced accuracy among pairs where both causes produced verified responses in the expected direction after the switch. A call of spatial change is correct in one arm and wrong in the age arm. A quiet classification counts as negative. The columns differ in the velocity fit and which bearings constrain that fit.

| Timing | Eligible / 1,080 | Constant acceleration | Same + sparse rays | Same + dense rays | Changing acceleration | Changing + dense rays |
|---|---:|---:|---:|---:|---:|---:|
| Age begins | 305 | 64.8% | 65.1% | 63.9% | 60.2% | 62.0% |
| Age clears | 174 | 61.2% | 68.1% | 64.9% | 55.5% | 72.4% |
| Speed drift, age begins | 266 | 62.2% | 62.2% | 61.7% | 58.5% | 59.4% |
| Speed drift, age clears | 144 | 58.7% | 65.6% | 63.9% | 54.5% | 72.6% |
| Receiver outage, age begins | 225 | 66.0% | 65.6% | 63.6% | 59.6% | 60.9% |
| Receiver outage, age clears | 111 | 59.0% | 66.2% | 61.7% | 56.3% | 73.4% |
| Extra jitter, age begins | 180 | 62.2% | 63.1% | 63.3% | 59.4% | 60.6% |
| Extra jitter, age clears | 109 | 58.3% | 65.1% | 62.8% | 51.4% | 70.6% |

In clean recovery the flexible camera fit called 126 of 174 spatial cases and 48 of 174 age cases spatial. Across **all** 1,080 opportunities, it correctly retained 129 spatial responses with silent controls and called 51 age histories spatial. The simpler velocity fit retained 113 and called 74 age histories spatial. These are cause comparisons, separate from measuring the displacement within a metre tolerance.

Sparse uses the actual bearing at each linked report. Dense keeps those observations and adds roughly five exposures per second between the first and last. It uses only frames delivered by the contributing update. For clean recovery the 365 response histories supplied 3,254 sparse and 17,675 dense bearings at the first decision. Identical histories are reused across methods and some arms. No new rendering was required.

We reconstruct each link by matching the stored tangent direction, projection strength, station and exposure to a unique delivered observation. A track key can only select that same observation sequence within its camera epoch. The estimator receives relative time and physical measurements. Ambiguous, missing or late anchors exclude a comparison. The table verifies linked counts separately. Both angular coordinates constrain a shared trajectory through orthogonal projection. A weak 100 m position prior sets approximate range. The alternative shifts velocity epochs earlier after a backward change or earlier before a forward change. The flexible model integrates continuous piecewise linear velocity with regularized acceleration changes at two-second knots. Timing support downweights closely spaced rays. Repeated frames remain correlated.

Adding frames to the constant acceleration fit was less effective than using sparse bearings in clean recovery. To isolate the role of sampling density in the flexible model we still need an equivalent sparse flexible fit. The present results are exploratory and require independent timing replication.

## Single-history classification and abstention

A second analysis fits acceleration separately within the two sides of the change. A constant age on one side cancels from its internal time differences. We compare the velocity change between the two means under ordinary spacing and under a shift of the spacing by the inferred lag. The predictive version includes the change in forecast uncertainty. Local restricts the comparison to four samples per side. Bend uses the mean of the two fitted accelerations.

The image alternative estimates along-track coordinates by intersecting the local travel line with a projected bearing constraint. A cubic fit to these positions supplies an optical speed trend. This method still depends on lateral position and heading. An initial minimum transverse projection of 0.30 excluded every usable development observation. We lowered it to 0.08 on development data, limiting amplification to 12.5 times. Even so, the image alternative alone gave only 50.5% balanced accuracy at clean onset.

Three logistic models use velocity scores alone, include image scores, or additionally optimize the score difference between paired training examples. Inference uses a single history. The first 54 matched development seeds supplied 728 eligible pairs including two measurement horizons. We trained only on age onset. The remaining 18 development seeds supplied 252 clip histories for an exploratory 98th-percentile cutoff, using the worst age score across conditions and horizons and retaining quiet histories. A separate strong-motion rule requires average acceleration of at least 1.5 m/s² and slope disagreement at most 1 m/s².

| First response | Linear | Velocity model | Joint model | Paired loss | Joint calls, age / spatial | With calibrated cutoff |
|---|---:|---:|---:|---:|---:|---:|
| Clean onset | 64.6% | 66.4% | 67.4% | 66.7% | 58 / 172 | 13 / 84 |
| Clean recovery | 61.2% | 60.1% | 58.9% | 58.9% | 87 / 118 | 14 / 44 |
| Drift onset | 62.4% | 62.6% | 62.8% | 62.6% | 71 / 140 | 36 / 83 |
| Drift recovery | 58.7% | 58.3% | 58.3% | 60.1% | 76 / 103 | 14 / 37 |

Percentages use eligible pairs. Counts use all 1,080 histories for each cause. Every age call counts against the rule. Spatial credit also requires a correct verified post-switch response and an originally quiet control. Suppressing an ordinary control cannot earn new credit. These figures use the first decision, with additional 3.5 s revisions in the CSV. The linear reference here profiles an unregularized common acceleration. The exposure comparison above uses a weak acceleration prior. The calibration cutoff did not guarantee a 2% age call rate under transfer, particularly with drift.

## What changed in the replication

We reused ten synthetic A320neo and DA62 camera clips with 108 fresh timing seeds, 797004 through 797111. The state change occurs 4.5–9.5 seconds into a clip, independently of the API queue change. State age ranges from 100 to 750 ms. Recovery starts with an old state or the equivalent spatial shortfall, then removes it. Both directions share an ordinary control, so their control counts must not be summed. Each shifted trajectory matches the age shortfall along the current velocity direction. At steady straight speed the observations can coincide exactly.

The drift stress reaches a signed 0.75–3.25 m/s speed error in two seconds. Loss removes 2.5 seconds of side-receiver updates. Jitter increases the correlated 90 ms timing noise to 162 ms. Each stress is tested separately. All use the same matched update keys and 1 Hz snapshot pipeline. The results depend on these assumptions. Paired standard errors group clips and arms within a timing seed and omit uncertainty from new imagery, optical calibration and field conditions.

## Reproduction

Use the earlier local Matched development tapes and Cadence836 cache. The transfer generator honors STOP in the run or parent folder, a UTC deadline and a free-space check. Use new output files.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString("o")
python -m airwatch.age_bridge_fit "$r/Matched" "$r/bridge.json"
python -m airwatch.age_transfer_trials "$r/Cadence836" "$r/Transfer" --until $until
python -m airwatch.age_bridge_results "$r/Transfer" "$r/bridge.json" "$r/transfer.csv"
python -m airwatch.age_exposure_results "$r/Transfer" "$r/Cadence836" "$r/density.csv" --until $until
python -m unittest airwatch.test_age_bridge airwatch.test_age_exposures airwatch.test_age_profile
```

## Planned independent timing check

We selected these comparisons after viewing the transfer results and before scoring the replication seeds. The replication reuses footage, with independent timing draws. It tests whether the clean recovery improvement persists and how much depends on optical weighting.

* Generate separate development sets with seeds 798003–798056 and 799002–799037 on the 14 development recordings. Reserve seeds 800001–800108 on the ten evaluation recordings for replication.
* Primary comparison uses clean recovery, first decision, paired balanced accuracy for changing acceleration with dense rays versus constant acceleration using velocities alone. Also report eligibility, false age calls and retained spatial responses over all 1,080 opportunities.
* Compare the flexible model with sparse and dense rays. Reduce the total scalar weight of the dense rays to match sparse support, then separately increase sparse weights to the dense total. These comparisons keep the angular observations fixed within each weighting condition. Scalar weight cannot equalize the information in different viewing geometries.
* Test an adaptive rule using the signed first estimate alone. Positive selects changing acceleration with dense rays. Negative selects constant acceleration with sparse rays. The input is the observed sign, never the simulated direction. Report both age onset and recovery, including drift, loss and jitter. The later revision retains the initial choice.

Use a new run folder. Both commands require a future UTC deadline within ten hours. If resuming, keep the same folder for generation and use a fresh output filename for scoring.

```powershell
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.age_replication "$r/Cadence836" "$r/Replication" --until $until
python -m airwatch.age_exposure_results "$r/Replication" "$r/Cadence836" "$r/replication.csv" --replication --until $until
```
