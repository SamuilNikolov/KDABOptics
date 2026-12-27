# Can static reference bearings separate camera drift from a displaced aircraft?

The [sparse reference follow-up](SPARSE_YAW.md) tests agreement across several exposures and the cost of withholding frames.

**With all eight simulated references available, median correction reduced control flags from 127 to 2 of 1,200.** That is a 10.42 percentage point reduction (paired SE 0.75). Without the pointing change the count was also two. Support for real simulated shifts stayed close to the stable camera result, 393 versus 389 of 2,400 (difference +0.17 points, SE 0.28).

**The same correction made things worse when 70% of reference observations were missing.** There were 339 control flags, 17.67 points above leaving the yaw error alone (SE 1.43). With only three matches, two bad readings can outvote one good reading. A reference check needs a way to reject uncertain estimates and withhold dependent claims. Even with full references, an additional 450 ms of hidden state age produced 76 control flags. Camera calibration cannot establish the aircraft measurement time.

[All 216 aggregate rows](metrics/pulse/marks.csv) · [Original camera stress test](OPTICAL_FAULTS.md)

## Results above 10 m

| Camera condition | Controls flagged / 1,200 | Affected groups / 1,200 | Supported shifts / 2,400 | Within 6 s |
|---|---:|---:|---:|---:|
| Stable baseline | 2 | 5 | 389 | 253 |
| Yaw, uncorrected | 127 | 189 | 467 | 390 |
| Mean | 31 | 69 | 451 | 347 |
| Median | 2 | 8 | 393 | 261 |
| Delayed | 7 | 20 | 425 | 302 |
| Sparse | 339 | 381 | 431 | 308 |
| Survey | 14 | 30 | 425 | 319 |
| Quiet | 2 | 5 | 390 | 258 |
| Older | 76 | 96 | 600 | 443 |

The median reduced control flags by 2.42 percentage points versus the mean (SE 0.38). A biased camera or older position sometimes helps a true shift cross the threshold in one direction while introducing errors elsewhere. Higher counts in the last two columns alone do not establish better performance.

## What was observable

Eight simulated static directions spanned −15° to +15° across the view. Every third exposure provided matched horizontal bearings. Each reference had a fixed survey error drawn with 0.01° standard deviation per clip and seed. Measurement noise had 0.02° standard deviation. Two randomly chosen readings at every update were corrupted by an extra 0.65° in the same direction as the programmed yaw step. The estimate used the median or mean of the wrapped differences from surveyed angles. It required three available matches.

Only estimates delivered by the exposure time could correct a frame. Updates arrived 30 ms after sampling and expired 600 ms after delivery. When no valid estimate remained the correction reverted to zero. The resulting yaw residual rotated all optical rays around local up before matching with released positions. Neither the imposed jump nor aircraft identity entered the estimator.

The nominal hidden age increased by 100–750 ms at the time of the pointing change, on top of the modeled state age, timing jitter, packet loss and velocity noise. Baseline has no camera fault or compensation. Yaw adds ±0.25° without correction. The other conditions include the same ±0.25° change and median correction with the following exceptions.

* Mean substitutes an arithmetic average of the wrapped differences.
* Delayed delivers the estimate after 500 ms.
* Sparse independently loses 70% of the reference measurements.
* Survey adds a common 0.12° error in the direction of the change to all measured references.
* Quiet runs the noisy, contaminated median correction with no yaw change.
* Older adds another 450 ms to the state age. This checks whether optical calibration can solve independent timing errors.

The simulated matches are an assumption. The study does not extract features from rooftop images, handle changes in pitch or roll, or measure survey accuracy at MicaPlex.

## Scoring

Every condition uses the same 120 fresh timing draws on ten reused clips, with a control and two persistent displacements of equal size and opposite sign. Shift magnitude was uniform from 10 to 65 m. Onset was uniform within three seconds either side of the timing transition. The frozen [original joint rule](ANCHOR.md) sees only delivered data. Its 2% development setting and strict 10 m reporting cutoff are unchanged. No new model was trained. The [stress study](OPTICAL_FAULTS.md) describes the additional methods in the CSV.

Count a supported shift only if a verified, correctly directed claim crosses the cutoff, no such above-cutoff claim ever exceeds the current signed truth or lacks optical support, and the matching control stays quiet. An affected group has at least one overstatement in any of the three arms of that condition. Paired standard errors use ten blocks of twelve timing seeds each. They do not account for reuse of scenes or selection of this experiment after the earlier yaw finding.

## Replay

Use the local optical cache and frozen models. Choose fresh output paths.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.landmark_trials "$r/Cadence836" "$d/Marks" --until $until
python -m airwatch.landmark_results "$d/Marks" "$d/marks.csv"
python -m unittest airwatch.test_landmark
```

Saved blocks spanned 02:17:54 to 02:24:29 UTC on 27 December 2026, 6 min 35 s excluding the first block and analysis. The simulation comprises 32,400 paired histories of up to 16 s each.
