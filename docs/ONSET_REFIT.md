# Quantifying an observed change on the first alert

The [camera analysis](BLOCK_CONTRAST.md) found 98 first estimates outside 5 m even among 288 fast-noise trials with a large 50 m shift. The level estimate can average across the onset. A short extrapolation can also mistake an instantaneous noise excursion for a translation. This development comparison will keep the **same alert and decision clock** throughout. No estimator can turn a missed alert into a detection.

## Separate measurements

* Estimate the change of observed **transverse disagreement** in local right and up coordinates. Each residual is the position report projected onto the plane perpendicular to that packet's optical ray. Optical up is the projection of the vertical onto that plane, normalized. It generally differs from geographic altitude.
* Fit a change in the **reported ENU trajectory** using its own position history. This yields east, north and vertical discontinuities relative to the assumed smooth trajectory. It does not independently measure optical depth, altitude, or actual aircraft position.
* For both, include the whole segment of discrepancies consistent with up to ±250 ms change in sample time, scaled by estimated velocity. Present the smallest compatible magnitude and width. The distance of the actual injected vector from this segment is for evaluation only. Noise and timing are separate.

## Methods

Analyze the last 18 reports including the decision, allowing 2 through 11 samples on the new side. For each potential onset form a generalized least squares step coefficient after removing the nuisance model. Use the largest fitted jump norm divided by its design scale to locate the split. Use actual times for a first-order error correlation of 0.7 per 200 ms. All components in one fit use a common split. Compare these optical estimates on exactly the same first alerts.

1. The original alert estimate.
2. A difference of ordinary optical means using the reported trajectory's fitted onset.
3. A correlated optical step using that same onset.
4. A correlated optical step with its own optical onset estimate.

The report nuisance model is a quadratic per local coordinate. The optical nuisance is a constant residual per tangent component. No slope is removed from optical residuals. A separate quadratic fit to the observed unit rays, scaled by mean reported range, estimates the apparent velocity at the split. Fit report velocity from the smooth part of the ENU model. Moving tangent axes, curvature, an abrupt velocity change, a pre-existing bias, drift and a poorly identified split can all violate these approximations.

Scale each fitted change using its design weight norm in the assumed covariance, multiplied by the larger of 1 m and pooled fit scatter. These are **uncalibrated scales**. The search over splits and conditioning on a first alert make nominal Gaussian confidence statements unreliable. Retain the standardized error to support later calibration. Measure coverage under distinct development and evaluation draws. Report missed, late and opposite estimates with explicit denominators.

A zero-delay replay and a simultaneous 200 ms change will share the same position and optical noise. Keep intervention time, sign, magnitude, aircraft type, camera truth and flight model out of all fits. Never replace an early estimate with a better later one based on ground truth.

## Trials and receiver

Refit895 reuses 680 development stations from Adaptive893, comparing the original Angle60 plus Robust 4.5 first estimate with the three optical alternatives and the separate report fit. The comparison is conditional on this detection policy and does not select it for deployment. Use all 320 circuit and 360 maneuver stations at 15 interventions, 8 error profiles and 2 delays. This is a paired re-analysis, with no new independent validation claim. Count the first indication over the entire station. An early indication masks the station for that profile. Keep missing responses, wrong directions and responses later than two seconds in the denominator. Verify unchanged baseline first responses against the earlier trials.

The 18-report receiver window accepts 100 to 300 ms spacing, matching the online comparison. Changing the camera center, track or association, a missing value or an excessive interval clears the history. Only the optional `--refit` switch enables this supplement. It implies `--contrast`, adding `reports[].refit` only when Robust 4.5 or its baseline indicates a discrepancy. Multiple overlapping measurements are diagnostics on one pass. Retain the earliest for scoring. Times refer to packet stamps. Read `decision_s` on the enclosing exposure for availability.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_onset_refit airwatch.test_refit_trials
python -m airwatch.refit_trials "$r/Refit895" --until $until
python -m airwatch.receiver --refit --events docs/examples/synthetic_tracks/squall.jsonl --id S04
```

On the portable squall example, the first linked fit estimated +24.89 m right and +10.37 m optical up. Separately the ENU report discontinuity was approximately 0.00 m east, +25.00 m north and +10.01 m vertical. This example has no added report noise. Its almost exact reported trajectory step is not evidence for centimeter-level optical localization. The heavy-rain radial example produced no Robust 4.5 indication, hence no refit. Both retained the full ordinary 80-packet output when the optional fields were removed.

Refit896 returns to the [camera study](BLOCK_CONTRAST.md) and the same 24 synthetic tracks. Reuse the frozen control and attribution outcomes. Recreate every verified first indication on shifted input and check its full audit against the original. A missing history stops the refit. Never replace that first response. The eight spatial cases use the same 12 report draws per clip and five noise profiles as Block891. A paired improvement is a change in prompt accuracy on the same trigger. No additional detections are possible. The report-only ENU fit is evaluated against a different target, so its estimates cannot count as optical gains.

```powershell
python -m airwatch.refit_camera "$r/Cadence836" "$r/Block891" "$r/Refit896" --until $until
python -m unittest airwatch.test_refit_camera
```

## Scale calibration rule

Split the analytical development stations by replicate index modulo four. Indices 0 and 1 within each group calibrate, 2 and 3 assess transfer. This keeps both signs within each half of each stratum. Entire correlated groups stay together. Do not fit scale multipliers on the image data. Keep the image reanalysis as a synthetic transfer check on previously studied recordings. Calibration and evaluation reuse underlying circuit paths. This is not prospective validation.

For each fit separately, pool prompt or late paired first measurements of abrupt non-radial spatial changes across calibration stations, profiles, sizes and timing arms. Include wrong signs. Exclude the zero-shift controls, radial-only case and ramp. Compute the empirical 95th percentile (higher order statistic) of distance from the spatial target to the timing segment divided by uncalibrated scale. Use that one multiplier across both families and the image replays. The distance threshold adds an isotropic radius to the segment. The reported lower bound is the larger of zero and nearest segment magnitude minus this radius. A positive lower bound is a sensitivity diagnostic. It is not a new alarm rule or a guarantee of 95% coverage. Show coverage and nonzero bounds among measured responses, and unconditional prompt accuracy over scheduled trials. Preserve the original first estimate and 5 m endpoint for comparison.

## Summary fields and checks

```powershell
python -m airwatch.refit_report analytic "$r" --publish "$r/Refit895Tables"
python -m airwatch.refit_report images "$r" --publish "$r/Refit896Tables"
python -m airwatch.check_refit
```

The image report loads the archived analytical factors. Both reports check the original pooled accuracy counts against the previous tables and the image report additionally checks the exact first responses. The analytical trial deliberately masks early responses, so its raw count may be lower. A checked but incomplete image window retains its original count and contributes no refit, even if a later window is complete.

* `measured` needs a response on a quiet matched pair and, for image estimates, verified attribution. All error quantiles and coverage counts are conditional on this denominator, even for wrong directions and late releases. Divide `accurate` by `stations` for first-response performance including misses.
* `required` is the minimum distance from the target to the ±250 ms segment. `timing_compatible` counts prompt signed estimates whose required distance is at most 5 m. The unknown timing correction is never chosen using the target for online estimates.
* `covered` counts targets inside the enlarged segment. `positive` counts bounds that exclude zero. Their intersection is `positive_covered`. A coverage failure and a bound that includes zero answer different questions.
* `up_positive` counts up-component intervals that exclude zero in either direction. `up_correct` requires a matching sign. Use these fields on vertical or sloped changes. Tiny up projections of horizontal displacements carry little practical information about altitude. `planar_error` is absolute right-axis error for optical fits and horizontal EN error norm for ENU.
* The image case name includes its nominal shift, so `size` is left at zero for this family. `mixed` includes 200 ms extra delay and 25 m north. The known delay is excluded from the spatial scoring target. `exact` counts selection of the first changed packet, independent of the final vector accuracy.

## Analytical re-estimation results

[Refit895 measurements](metrics/refit_895/summary.csv) · [Calibration factors and study inputs](metrics/refit_895/manifest.json)

The archive has 816,000 comparisons on 680 development stations. The transfer half has 340 stations. Pooling the 12 abrupt non-radial shifts, both delays and eight profiles gives 65,280 **repeated** trials per method. The unchanged first alert provided 40,040 measured pairs. Of the scheduled trials, 22,439 met the prompt accuracy endpoint originally. The correlated optical fit using the report split (Linked) raised this to 26,023, with 5,549 gains and 1,965 losses. The optical split gave 26,025. Ordinary means gave 22,183.

| Change on transfer stations | Measured | Original | Means | Linked | Optical split |
|---|---:|---:|---:|---:|---:|
| Nominal 25 m lateral | 263 | 237 | 230 | 256 | 256 |
| Fast 3 m noise, 25 m lateral | 113 | 63 | 106 | 98 | 98 |
| Fast 3 m noise, 50 m lateral | 337 | 170 | 316 | 287 | 287 |
| Fast 3 m noise, 25 m vertical | 220 | 133 | 207 | 193 | 193 |
| Nominal 25 m vertical plus 200 ms delay | 332 | 158 | 160 | 177 | 177 |

Each count uses 340 scheduled opportunities. A missed alert cannot be rescued by a better fit. Means did particularly well with fast 3 m noise. It lost ground under combined noise, where the nominal-clock 25 m lateral result was 127 versus 197 originally and 194 for Linked. The correlation and variance of the report errors were unknown to the fits.

**Altitude and timing.** With a 25 m vertical change and simultaneous 200 ms delay, Linked recovered the signed optical up component within 5 m by two seconds in 320/340 trials but the full transverse vector in only 177. The separate ENU discontinuity recovered the reported vertical step in 331/340 but all three components in just 33. An error in the sample time can dominate the horizontal difference during rapid motion. No result here provides absolute altitude from one camera.

**The pooled allowance fails under a noise transition.** The scale multiplier learned on 40,628 calibration responses was 3.1515 for Linked. Its timing segment plus radius covered 38,338/40,040 measured transfer targets (95.75%). By profile that ranged from 4,537/5,642 (80.41%) when the error doubled at the change to 4,017/4,024 (99.83%) under fast 3 m noise. This large conditional failure rules out treating the pooled radius as a general 95% region. For the 25 m lateral switch arm without added delay, even the report-only fit incorrectly excluded zero vertical change in 15/257 measured trials. Investigate heteroscedastic bounds before attaching confidence labels.

## Synthetic image results

[Refit896](metrics/refit_896/summary.csv) has 57,600 comparisons including the limited-support drift arm. On the seven abrupt interventions, 10,080 clip and noise pairs per method gave 4,276 raw responses. Of 3,622 checked first responses, 3,520 had the required uninterrupted history for a refit. The remainder count against the replacement estimate. Original prompt accuracy was 2,521/10,080. Linked improved that to 2,853 with 537 gains and 205 losses, Optical to 2,855 and Means fell to 2,315.

| Case | Alerts | Verified refits | Original accurate | Linked accurate | Linked median error |
|---|---:|---:|---:|---:|---:|
| Nominal 25 m lateral | 200 | 185 | 181 | 182 | 1.89 m |
| Fast 3 m noise, 25 m lateral | 114 | 112 | 76 | 107 | 2.65 m |
| Fast 3 m noise, 50 m lateral | 288 | 186 | 99 | 167 | 2.81 m |
| Fast 3 m noise, 25 m north and 200 ms delay | 73 | 72 | 39 | 65 | 2.94 m |

Each row has 288 scheduled opportunities. The 50 m result illustrates the difference between conditional precision (167/186) and end-to-end performance (167/288). Ninety alerts lacked verified attribution, and 12 more lacked uninterrupted history. The fit changes no alert times or identities. Under fast noise, the 10 m vertical arm still had no alert. For the 25 m lateral switch, Linked recovered 115 accurate results compared with 91 originally. Even when point estimates improved, the pooled scale transferred poorly. See the [conditional coverage analysis](CONDITIONAL_COVERAGE.md).

For the B739 feed A in the [paired film](BLOCK_CONTRAST.md), the original first-response error was 1.82 m, which Linked reduced to 0.61 m at the same exposure. Feed B still missed. The movie retains its original measured values.
