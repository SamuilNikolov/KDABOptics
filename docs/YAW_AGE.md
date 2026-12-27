# What remains measurable when the camera and state clock both change?

The [measurement comparison](MEASUREMENT_AIDS.md) isolates a hypothetical position timestamp and a separate set of static camera references.

**Adding a directional allowance to the previous regression supported 255 of 21,600 shifted histories, up from 197 with recalibration alone.** That is a paired gain of 0.27 percentage points (SE 0.06). Neither flagged any of 10,800 unshifted controls above 10 m. Two shifted histories contained excessive claims with the combined allowance, compared with one after recalibration alone. The very low support rate matters more than the zero observed control count.

An exploratory model trained on the largest errors within each group **after** subtracting a physical allowance supported 476 histories (2.20%). It improved on recalibration by 1.29 points (SE 0.20) but flagged two controls, both from the same underlying clip and timing draw. The largest false limit was 11.16 m. **None of the 6,048 shifts below 25 m qualified under that model.** This test gives no basis to rely on it for small shifts.

[Aggregate results](metrics/pulse/yaw_age.csv) · [Size, onset and excess magnitude](metrics/pulse/yaw_age_sizes.csv) · [Parameters](metrics/pulse/yaw_age.json)

## At a reporting threshold strictly above 10 m

The calibration target is 2% per development group. The ahead and behind columns split the supported histories by initial direction. Each sign has 10,800 opportunities. Excess counts in the last column are groups out of 1,200.

| Rule | Supported | Initially ahead | Initially behind | Within 6 s | Controls flagged | Affected groups |
|---|---:|---:|---:|---:|---:|---:|
| Prior | 1,067 | 173 | 894 | 565 | 46 | 24 |
| Recal | 197 | 14 | 183 | 90 | 0 | 1 |
| Angle | 60 | 8 | 52 | 28 | 0 | 0 |
| Envelope | 255 | 27 | 228 | 125 | 0 | 2 |
| Wide | 161 | 27 | 134 | 82 | 0 | 0 |
| Scaled | 95 | 30 | 65 | 46 | 0 | 0 |
| Row | 102 | 17 | 85 | 50 | 0 | 0 |
| Group | 90 | 3 | 87 | 45 | 0 | 0 |
| Physics | 476 | 32 | 444 | 236 | 2 | 1 |

The unchanged prior rule showed why the tests need combinations. It flagged zero controls under the age or yaw change alone, but 12 of 1,200 when both were applied together. Its 46 control flags across all conditions had a median maximum false limit of 18.10 m and a worst case of 35.34 m. When counting every positive limit, including those at or below 10 m, it overstated in 37 groups (3.08%). The newer rules are more conservative.

| Initial size | Opportunities | Recal | Envelope | Physics |
|---|---:|---:|---:|---:|
| 10 to under 25 m | 6,048 | 4 | 7 | 0 |
| 25 to under 45 m | 7,830 | 45 | 44 | 62 |
| 45 to 65 m | 7,722 | 148 | 204 | 414 |

Even at 45–65 m, physics supported only 5.36%. It supported **zero of 2,400** in the stable condition. Hidden age can amplify an apparent backward shift or cancel a forward shift. The largest shifted-history excesses were 1.91 m for recal, 5.86 m for envelope and 10.10 m for physics. No method establishes the cause.

Transfer scoring reproduced the prior results at all published cutoffs. On the [earlier camera stress study](OPTICAL_FAULTS.md), physics supported 145 histories versus 473 for the prior, with zero versus three control flags. On [dynamic shifts](ANCHOR.md) the corresponding counts were 70 and 230 with no control flags. Neither transfer panel is fresh evidence for model selection. No live threshold changed.

## Independent changes in state age and pointing

The simulator uses reported 1 Hz releases, camera arrivals, state noise and timing variation from the [timestamp study](STATE_STAMP.md). The detector receives no true measurement times. The initial state age is 250 ms plus a fixed random phase within ±80 ms and correlated jitter with a 90 ms scale, clipped to 1–600 ms. The **additional** age in the main challenge is 550–1,200 ms. The pointing step ranges from 0.05° to 0.25° in either direction, starting independently within two seconds of the clock change. The simulator rotates all optical rays before association. No surveyed reference is available to the estimator.

Each draw uses a control plus matched forward and backward displacements, uniform in size from 10 to 65 m. Displacement starts within three seconds of the timing transition. The following nine conditions share the draw.

* Stable has no extra delay or camera change. Age and yaw introduce only the named effect. Coupled includes both.
* Recover starts with 100–750 ms extra age and removes it at the transition. The imposed displacement reverses three seconds after its own onset. The camera step remains.
* Ramp introduces the same total camera change over three seconds and grows the displacement over five. Outage takes away one receiver for 2.5 s. Lag adds about 400 ms of unreported image age. Drift adds a speed bias reaching ±0.75–3.25 m/s over two seconds and grows the displacement over two seconds. These four variations include the longer age increase.

## Which allowances are compared?

Start with the [current signed optical projection](ANCHOR.md) corrected by 250 ms of reported motion. Subtract an allowance from its absolute value, then a calibrated multiple of an uncertainty scale. Clip to zero and restore the sign. The [prior model](OPTICAL_FAULTS.md) uses its original regression and calibration. Recal recalibrates that regression on these new conditions. The primary comparison is envelope versus recal. The remaining models are exploratory.

* **Angle** uses the apparent shift from 0.25° times the estimated range, divided by the transverse motion fraction, plus 750 ms of travel for a negative projection or 200 ms for a positive one. These terms are sensitivity settings, not guaranteed physical bounds. The earlier stress panel influenced this design.
* **Envelope** uses the larger of the angle allowance and the prior regression allowance. **Wide** raises the backward budget to 1.2 s. **Scaled** keeps the prior regression allowance and adds half the angle and timing terms in quadrature to the scale instead.
* **Row** fits the previous smoothed 90th percentile regression on 50 input features, including the directional allowances and optical motion. **Group** instead minimizes the mean normalized allowance plus ten times the mean positive worst excess for each clip and seed. It uses smooth approximations to the maximum and positive part, a ridge penalty and 160 full-batch Adam steps. At inference it clips the linear prediction at zero. **Physics** learns this grouped correction for the error remaining after the angle allowance and adds it to that allowance.

Only the first 24 development timing seeds on 14 training clips fit the regressions. The next 24 seeds calibrate each rule using the maximum excess over all current releases, signs, controls and conditions. For the nominal 2% target use rank 331 of 336. The final multiplier cannot go below zero. Both grouped models reached this limit at both calibration levels. This can leave an overly conservative predictor unchanged.

## Reading the tables

Each held study has 120 timing seeds on ten reused synthetic clips. A control flag is any above-threshold claim in an unshifted history. A group is affected if any claim above threshold exceeds its verified current directional truth in any arm or condition. Support requires at least one qualifying claim, no excess anywhere above threshold in that shifted history and no matched control flag. A correct sign alone is insufficient. A direction that starts ahead can reverse in the recovery condition.

The [size and onset breakdown](metrics/pulse/yaw_age_sizes.csv) groups histories only after inference. Small starts at 10 m and ends before 25 m, medium ends before 45 m and large includes 45–65 m. Near includes onsets within ±1 s of the clock transition. Earlier and later cover the remainder. In this file the all-condition excess counts sum condition triplets. The main file takes a union over the nine conditions per clip and seed. Severity is the largest excess for a history, summarized over excessive histories only. The paired standard errors use ten blocks of twelve timing seeds. They do not capture uncertainty across airports, optical detectors or installations.

## Reproduce

The coupled panel requires the local optical cache. Transfer scoring also needs the earlier Anchor and Fault archives. Use new output names and omit `--freeze` to reuse the published parameters.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.yaw_age_trials "$r/Cadence836" "$d/YawAge" --until $until
python -m airwatch.yaw_age_results "$d" "$d/yaw_age.csv" --freeze "$d/yaw_age.json"
python -m airwatch.yaw_age_sizes "$d/YawAge" "$d/yaw_age_sizes.csv"
python -m unittest airwatch.test_yaw_age
```

The first and last saved blocks were 02:29:02 and 02:37:36 UTC on 27 December 2026, 8 min 34 s apart, excluding the first block and scoring. The new held study covers 32,400 histories of up to 16 simulated seconds each.
