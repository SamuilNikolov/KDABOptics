# Which measurement helps at 1 Hz?

The [unknown age study](UNTIMED.md) removes the position timestamp and tests changing age, including recovery and repeated delay.

The [distance comparison](AID_DISTANCE.md) keeps the decisions fixed and tests four ways to estimate displacement at the first qualifying report.

**Persistence matters.** The [clearance and reversal test](AID_CYCLE.md) found that the same step detector often continued reporting a shift after it disappeared.

**An independent position timestamp made the largest difference.** With hidden latency and a moving optical reference, the primary camera check supported 241 of 2,400 shifted histories. A simulated 50 ms position clock raised that to 885. Combining it with surveyed camera bearings raised the count to 1,108 (46.17%). The paired gain was 36.13 percentage points over the original inputs (SE 1.33) and 9.29 points over the extra clock alone (SE 0.95).

**Timing accuracy remains an assumption.** The 50 ms clock here measures when the position was sampled. No such clock is established for a live feed. A 300 ms clock change produced 61 false flags in 1,200 controls, even with the surveyed camera. The experiment uses synthetic persistent shifts and tests the current payload at every release. It cannot identify the source of the discrepancy.

[All comparisons](metrics/pulse/aids.csv) · [Frozen parameters](metrics/pulse/aids.json) · [Earlier clock experiment](FINE.md) · [Combined timing and camera faults](YAW_AGE.md)

## How often was the distance right?

Use the verified motion check at the 2% development setting. Count only claims strictly above 10 m. The first two result columns use **all 2,400** shifted histories as the denominator. An affected triplet has an excessive claim in either shifted history or the control. A supported lower limit does not imply an accurate point estimate.

| Additional measurement | Supported shifts | Within 5 m | Controls flagged / 1,200 | Affected triplets / 1,200 | Mean absolute error on supported histories |
|---|---:|---:|---:|---:|---:|
| Neither | 241 | 10 | 16 | 20 | 35.26 m |
| Surveyed camera bearings | 231 | 5 | 11 | 16 | 39.06 m |
| Position clock | 885 | 563 | 1 | 9 | 6.12 m |
| Both | 1,108 | 661 | 0 | 28 | 7.39 m |

The combined approach measured 27.54% of all shifts within 5 m, up 27.13 percentage points from the original inputs (paired SE 1.19). Of the 1,108 supported shifts, 1,074 were indicated within six seconds. Only 5 of 241 supported shifts were initially ahead with the original inputs, versus 552 of 1,108 with both aids. The combined rule still overstated the current displacement in 29 shifted histories. Counting every positive limit including those at or below 10 m affected 42 of 1,200 triplets, exceeding the development target.

## Sensitivity and measurement quality diverge

With both aids the learned step allowance supported 1,243 shifts, a gain of 5.63 points (SE 0.63) over the primary check. It measured only 569 within 5 m, a loss of 3.83 points (SE 0.57). The simpler motion estimate without an optical change check supported 1,037 and measured 674 within 5 m. It flagged one control. It still depends on an optical link.

| Shift | Opportunities | Verified supported | Verified within 5 m | Learned step supported | Learned step within 5 m |
|---|---:|---:|---:|---:|---:|
| 10 to under 25 m | 684 | 89 | 55 | 161 | 110 |
| 25 to under 45 m | 852 | 469 | 330 | 512 | 288 |
| 45 to 65 m | 864 | 550 | 276 | 570 | 171 |

## What if the extra clock is unreliable?

The standard verified rule with both aids supported 873 histories under a ±300 ms clock change. It measured 342 within 5 m and overstated in **244 of 1,200 triplets**. A separate stress calibration brought that down to 12 affected triplets with no flagged controls but measured only 286 within 5 m. With the ordinary clock the same conservative setting reduced supported histories from 1,108 to 791.

When timestamps went missing, the standard method supported only 190 shifts and measured 106 within 5 m. A stable camera, gradual rotation or sparse matches alone each left more than 1,090 supported. These comparisons depend on the modeled loss and reference assumptions. A rooftop trial needs to record which clock each field uses and retain separate camera exposure and arrival times.

## Matched sensor configurations

Every configuration uses the same optical observations, reported velocity and keyed 1 Hz release pipeline. Raw means there is no additional reference clock or pointing correction. Camera adds surveyed bearings. Clock adds an independent simulated timestamp attached to the position itself. Both uses both aids. Each configuration is calibrated separately. Differences measure the effect of changing the inputs **and recalibrating for them**.

Each draw has a persistent 10–65 m displacement in either direction and an unshifted control. The displacement starts uniformly within three seconds on either side of a hidden 550–1,200 ms age increase. The usual modeled age, timing jitter, losses and duplicate handling remain. A changing speed bias reaches ±0.75–3.25 m/s over two seconds. One receiver has a 2.5 s outage. Yaw changes by ±0.05–0.25° within two seconds on either side of the age change. All simulations use the [same underlying clock and motion model](YAW_AGE.md).

* **Clock.** Add 50 ms Gaussian timing noise clipped at three standard deviations. Advance a reported point by its reported velocity times the interval from its attached timestamp to the comparison epoch. Omit points without a stamp or outside the supported interval of −750 ms to 2 s. The projected optical estimate uses zero additional centering. Raw observations retain the nominal 250 ms correction. Neither a packet receipt nor a snapshot clock supplies this new measurement.
* **Camera.** Every third frame yields eight simulated static bearings. Use the median wrapped error, with a 30 ms delivery delay and 600 ms expiry. Two matches per update have 0.65° contamination. Their error sign is drawn independently of yaw. Survey and measurement standard deviations are 0.01° and 0.02°. Corrections apply before association and use only delivered measurements. This assumes matched references. No feature detector ran on roof images.
* **Transfer.** Keep both aids and test a stable camera without yaw or correction, 70% reference loss with the [strict rule](YAW_BUFFER.md), a three-second camera rotation, a ±300 ms step in the attached clock, or 30% missing stamps plus a 2.5 s gap. Use the same frozen both-aid rule in all five cases. Stress calibration keeps its weights but takes the worst excess per group across these five variants and the both-aid baseline.

An independent replay of all 1,200 held schedules counted 13,817 unique released position opportunities before the last optical deadline check. Of those, 13,811 passed the ordinary stamp check, 13,791 passed with a jump and 8,555 remained with missing stamps. The 5th, 50th and 95th percentiles of measurement age relative to the comparison epoch were 120, 729 and 1,430 ms. Simulated stamp error had a 49.6 ms standard deviation.

## What the methods can see

The primary method, **verified**, estimates the displacement from a fitted change in integrated motion. It requires a linked camera view, usable current projection, at least 7 m fitted magnitude, projected motion above the noise floor and improvement in the camera fit. Its name refers to the camera check. It does not know the true identity. The alternatives are exploratory.

* **Motion** retains the link and geometry checks but skips optical corroboration of the change. **Ray** uses only the current optical projection for the estimate. **Match** also requires the verified change to agree with the sign of the current projection.
* **Intersection** takes the smaller magnitude on sign agreement. **Fusion** blends motion and camera distances by their relative uncertainty. The two estimates share noise, so calibration still uses observed errors.
* **Learn ray** and **learn step** predict nonnegative allowances using [upper quantile regression](HISTORY_FLOOR.md). Their 34 features describe motion, view geometry and agreement with earlier observations. They use the ray and match eligibility rules respectively.

Use the first 24 training seeds on 14 clips to fit the regressions, then a separate 24 to calibrate the maximum over all eligible observations and each matched triplet. At the 2% development setting use rank 331 of 336 maxima. The held observations are 120 fresh seeds on ten reused synthetic clips. Paired standard errors use ten blocks of twelve timing seeds. No condition, shift magnitude, true identity, future observation or true change time is fed to a fitted estimator.

A supported history has a claim above threshold, no overstatement above that threshold at any time and a quiet matched control. Unverified optical associations have zero credit. The within-5 m column additionally requires a point estimate within 5 m at the **first** qualifying claim. Mean absolute errors are conditional on supported histories. The lower limit used to decide whether to claim is separate from the estimated displacement. The small, medium and large bands divide injected sizes at 25 and 45 m.

## Reproduce

Use the local optical cache and new output names. Omit `--freeze` to use the published model.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.aid_trials "$r/Cadence836" "$d/Aids" --until $until
python -m airwatch.aid_results "$d/Aids" "$d/aids.csv" --freeze "$d/aids.json"
python -m unittest airwatch.test_aids
```

The 32,400 paired held histories each cover up to 16 simulated seconds. The first and last saved blocks were 02:42:03 and 02:48:49 UTC on 27 December 2026, 6 min 46 s apart excluding the first block and analysis.
