# Testing a local estimate of report noise

The [two-window comparison](BLOCK_CONTRAST.md) exposed a tradeoff. A fixed scale suitable for fast 3 m noise can produce many false peaks at 6 m noise. Applying a large allowance to every observation misses shifts that are visible when noise is lower. The work here tests whether local evidence about noise can recover some of those missed responses. It is a development experiment.

## Proposed measurement

Keep the eight reports before and six reports after each candidate split, including their actual timestamps. The point being tested is the middle of three adjacent scores. It becomes available on the following report. A candidate needs the earlier Timed rule, including directional agreement and the full ±250 ms apparent motion allowance. Re-evaluate only these candidates.

For each position component, allow an unknown quadratic trajectory and an unknown step at the split. This prevents the hypothesized translation or ordinary acceleration from counting directly as unexplained scatter. For each covariance model, evaluate the restricted Gaussian likelihood of the remaining variation. Whiten the first sample using the assumed stationary standard deviation. Whiten subsequent samples using the actual time separation and a first-order autoregressive model. Include both the noise determinant and the determinant of the whitened design Gram matrix. The residual likelihood sums the three component contributions. A dense covariance calculation serves as the reference test.

Use the same six position models as the block study. The shortest history contains 14 reports, the longest 30. Both end on the candidate maximum. The longer history retains the final six-sample split. Keep all models within a specified amount of the best minus twice log likelihood. For a rule requiring both windows, a higher-noise model accepted by either window increases the required displacement. Missing long history disables that addition. Retain the limited scale as a minimum. The angular error terms and the report range used to scale them stay unchanged.

| Addition | 14-report tolerance | 30-report tolerance | Required score |
|---|---:|---:|---:|
| Best14 | 0 | — | 4.75 |
| Plausible14 | 4.61 | — | 4.75 |
| Cautious14 | 9.22 | — | 4.75 |
| Plausible30 | — | 4.61 | 4.75 |
| Dual30 | 4.61 | 4.61 | 4.75 |
| Strict30 | 9.22 | 9.22 | 5.25 |

The two tolerances correspond roughly to relative likelihood ratios of 0.1 and 0.01. These are heuristics. The sampled track, camera and aircraft dynamics need not follow any of the six models. The angular uncertainty and position errors are not independent once range or association is wrong. The score has no guaranteed false alarm probability.

All methods keep Angle60, which combines a conservative sustained level with a short jump test. The six additions also retain Robust 4.5 as a fallback. Dual5 and Strict5 use the corresponding two-window additions with Robust 5 instead. Both fixed fallbacks run separately for comparison. The additional stronger fallback was included after a pilot control circuit produced spurious peaks under 6 m noise at correlation 0.8.

## Combined controls

Adaptive892 tests the union of all branches on the same 5 Hz report sequence. A block peak can be absorbed by an active level, create a new episode, or join two existing episodes. The test counts actual starts after combining the decisions, individual block peaks, active samples contributed by the block alone, and starts attributable to those extra samples. It also counts clusters with a 10 s separation. Every setting covers 30 draws on each of five circuits, or 31 simulated hours per method. The nominally unshifted controls have no persistent geographic translation.

Twelve settings follow Block889 with different draws. Two further settings introduce 6 m errors with correlations 0.55 and 0.8, between grid values. A third alternates every ten seconds between fast 3 m errors and 6 m errors at correlation 0.65. The two processes share innovations. This sudden switch does not simulate arbitrary radio or receiver failures. All settings belong to development, including the pilot draws.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_adaptive_contrast airwatch.test_adaptive_controls
python -m airwatch.adaptive_controls "$r/Adaptive892" --until $until
```

## Paired shift experiment

Adaptive893 uses the same 320 development circuit stations and 360 new maneuver draws with a separate sensor seed namespace. Use the original eight analytical error profiles, stationary 6 m errors with correlations 0.65 and 0.8, a 3 m to 6 m scale switch at the shift, and a change from fast 3 m to intermediate 6 m noise at the shift. The switching profiles and matched controls use the identical change in measurement errors. The detector receives only actual sample times, reported positions and observed bearings.

All 41 interventions and zero-shift controls run both with and without 200 ms of additional sampling delay beginning at the change. An Angle60 indication always wins a tie. The first measurement must estimate the transverse discrepancy at release with the right sign and at most 5 m error within two seconds. Report both gains and losses relative to Angle60. The known trajectory and injected position shift enter only in scoring.

When the added contrast wins, retain the actual point error and the distance of its error vector to the ±250 ms segment along measured apparent motion. This latter distance, called `required`, is the **minimum residual error after allowing a change in timing**. Scoring it needs the withheld target. It cannot be used to choose a timing correction in the stream. The separate `nearest` field is observable and measures the smallest disagreement over the same possible shift in time. The width is the largest minus smallest compatible magnitude. The right and up component minima are separate projections and need not occur at the same timing adjustment. These geometric sensitivity limits exclude all other errors.

```powershell
python -m unittest airwatch.test_adaptive_trials
python -m airwatch.adaptive_trials "$r/Adaptive893" --until $until
```

### Audit

Both tables retain matched denominators. For controls, `paired` counts position windows available after warm-up, `eligible` counts opportunities to evaluate a block peak and `only` counts block indications when Angle60 was quiet. The active fraction uses paired windows. `extra` counts episodes that start on a block-only sample. For shifts, `block` counts first indications attributable to a block. `timing_possible` counts prompt signed block estimates with at most 5 m error for at least one allowed timing change. `timing_only` is the subset where the observed estimate exceeded 5 m. Neither earns credit for an accurate measurement unless the original estimate met the endpoint. Conditional width and timing quantiles use signed block responses only.

```powershell
python -m airwatch.adaptive_report controls "$r/Adaptive892" --publish "$r/Adaptive892Tables"
python -m airwatch.adaptive_report shifts "$r/Adaptive893" --publish "$r/Adaptive893Tables"
python -m airwatch.check_adaptive
```

## Combined control results

[Adaptive892](metrics/adaptive_892/summary.csv) contains 8,370,000 scheduled reports across 15 settings. Each setting covers 31 analytical hours. These counts are **episode starts**, including the Angle60 baseline. A fresh start requires an inactive previous sample. This table shows particularly informative conditions.

| Policy | Larger 6 m | 6 m, ρ = 0.65 | 6 m, ρ = 0.8 | Sudden switch | 30 s scale switch |
|---|---:|---:|---:|---:|---:|
| Angle60 | 0 | 0 | 0 | 0 | 18 |
| Robust 4.5 | 0 | 11 | 9 | 3 | 18 |
| Robust 5 | 0 | 1 | 3 | 0 | 18 |
| Best14 | 126 | 199 | 1,733 | 100 | 73 |
| Plausible14 | 9 | 51 | 415 | 24 | 27 |
| Cautious14 | 0 | 11 | 13 | 3 | 19 |
| Plausible30 | 4 | 13 | 332 | 67 | 28 |
| Dual30 | 1 | 12 | 83 | 6 | 20 |
| Strict30 | 0 | 11 | 10 | 3 | 19 |
| Dual5 | 1 | 5 | 79 | 4 | 20 |
| Strict5 | 0 | 1 | 4 | 0 | 19 |

**No combined policy met 0.5 starts per hour in every setting.** All variants were quiet in the nominal, fast 3 m, persistent optical and delay-only settings. Best14 severely underestimated a 6 m process with correlation between grid entries. It reached 55.90 starts per hour and 0.311% active, also exceeding the active fraction goal. Strict5 had at most four starts outside the scale-switch setting. Its maximum active fraction was 0.0142%.

Replaying each affected Angle60 scale-switch circuit identified all 18 baseline starts as jump responses. In 17 the fitted split was the first noisier sample, and one was approximately 0.4 s later. Fitted report jumps were approximately 9.4 to 16.5 m. The sustained level radius exceeded the actual residual throughout these starts. A sudden doubling of the same underlying colored measurement error can mimic a genuine displacement. Improving a separate block rule alone cannot remove these events. Evaluate constraints on the short jump branch and quantify the loss of small real changes before selecting a policy for validation.

## Station results

The [verified station archive](metrics/adaptive_893/summary.csv) contains 7,360,320 analytical method comparisons. The underlying sample remains [680 stations](metrics/adaptive_893/stations.csv). Counts below require a prompt, correctly directed estimate within 5 m on the 25 m lateral arm with a quiet paired control and no extra delay. Each entry gives circuit hits out of 320 followed by maneuver hits out of 360.

| Setting | Angle60 | Robust 4.5 | Cautious14 | Strict5 | Plausible30 |
|---|---:|---:|---:|---:|---:|
| Nominal | 236 / 250 | 236 / 248 | 239 / 255 | 240 / 254 | 239 / 252 |
| Fast 3 m | 42 / 35 | 85 / 55 | 96 / 63 | 55 / 44 | 196 / 199 |
| Combined | 200 / 200 | 198 / 195 | 200 / 198 | 197 / 198 | 213 / 213 |
| Intermediate 6 m | 0 / 0 | 26 / 17 | 26 / 17 | 8 / 5 | 27 / 17 |
| Sudden switch | 16 / 20 | 42 / 33 | 43 / 34 | 29 / 25 | 91 / 89 |

Plausible30 recovered many fast-error shifts but gave 332 starts in the 31-hour off-grid 0.8-correlation control. Cautious14 and Strict5 offer smaller gains with better controls. Across non-radial signal arms including both timing settings, Cautious14 gained 6,449 prompt accurate responses and lost 2,858 relative to Angle60. Strict5 gained 3,708 and lost 2,121. Repeated station comparisons are paired. These are not counts of independent flights. No method met every control goal.

**Timing remains a major source of ambiguity.** For fast 3 m errors, Cautious14 dropped from 63 to 43 prompt accurate maneuver estimates when 200 ms additional lag coincided with the 25 m displacement. Of 58 signed first responses from the added block, 19 were prompt and accurate, and 38 more were compatible with some timing correction within ±250 ms. The median range of possible magnitudes spanned 9.51 m versus 3.75 m without extra delay. Those 38 cannot be counted as correct without independently establishing the lag. Even the Angle60 reference responded to 20/360 radial-only maneuver shifts with simultaneous delay and a noise scale change. Such responses cannot establish depth.

Next compare [scale-aware jump rules](SCALE_CHANGES.md) and [first-alert refits](ONSET_REFIT.md) on development measurements before making a new prospective selection.
