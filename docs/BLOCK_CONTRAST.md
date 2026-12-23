# Development plan for rapidly changing measurements

The [first analytical comparison](PASS_RESULTS.md) identified rapid 3 m position errors as a large remaining failure. Keeping the same marginal error while reducing the correlation between consecutive 5 Hz samples made the nine-sample jump estimate much less reliable. A time offset starting at the same instant also confounds a spatial change. The analysis below is separate development work.

## Compare a short average on each side

1. Use only observed times, linked bearings and reported ENU positions relative to one optical center. Break the window when an observation, position or link is lost. The known intervention time never selects a window.
2. At each eligible report compare the latest six samples to the preceding eight. Compute the difference of the **optical residual means** in camera right and up. This measures a change in disagreement, so a constant pre-existing offset can disappear. Keep the level test in parallel.
3. Derive the noise scale using the actual signed contrast weights and packet separations. Include both fast and slow position covariances, and range-dependent persistent optical errors. Simulate controls including changes in timing, turning, noise transitions and combined errors. Track starts and active fractions, including starts attributable to this test alone.
4. A timing change can rotate or shrink an observed displacement. Use the apparent motion in the image and reported scale to estimate a transverse velocity vector. Compare the observed contrast with the entire segment of possible motion during an assumed timing change. Track both the original disagreement and the smallest displacement consistent with this allowance. Report how often a real shift is lost because it is indistinguishable from timing.
5. Measure the earliest causal response. An initially partial window can underestimate a step. Predeclare any additional fixed-delay refinement. A later peak selected using the injected time or magnitude cannot replace the first response.

## Acceptance questions

* Does this add accurate 25 m lateral responses under fast noise? Keep vertical, oblique, gradual and radial changes as separate outcomes.
* How often do clean conditions lose a previously accurate first estimate? Compare per-station gains and losses, even if the net effect looks favorable.
* Do report-only timing jumps or ordinary measurement errors create persistent indications? Compare with the existing 0.5 episodes/hour and 0.1% active-sample development goals.
* Can the same calculation be made online with bounded memory, with a verified match to the analytical comparison?

Select variants on development draws only. A new confirmation requires new measurement seeds, appropriately separated motion samples and a committed test specification. These experiments address disagreement between measurements. They cannot identify a radio interference source.

## Implemented development comparison

Block889 estimates how often the **additional** rule fires on otherwise unchanged circuits. Use 30 independent draws per aircraft for 12 settings, reusing innovations across related settings. The last four conditions use the earlier development simulator with new seed indices. They include a 3 m to 6 m noise switch every 30 seconds and 6 m noise at different correlations with and without timing jitter. The other eight use the [paired measurement simulator](INTEGRITY_VALIDATION.md). The combined and interrupted condition includes a delay and one second of bearing loss every twenty seconds. A new uninterrupted interval needs 16 reports to test its first peak.

Take the maximum contrast variance over three position models (3 m with correlations 0.4 or 0.9 and 6 m with 0.975) for the limited scale. The wide scale also includes 6 m with correlations 0.4, 0.65 and 0.9. Add the larger optical variance at 0.06° with correlation 0 or 0.95, plus a 0.03° common alignment term. These approximations assume the optical axes rotate very little within a window. They do not bound arbitrary changes in sensor noise. Plain takes the unadjusted norm over the limited scale with threshold 4.75. Timed uses the same scale and threshold after allowing ±250 ms of motion. Four robust rules use that allowance and wide scale with thresholds 4, 4.5, 5 and 5.5. No distributional tail probabilities are implied by these scores.

The clock allowance uses the chord of the endpoint bearings scaled by mean reported range, expressed in the tangent axes at the split. Test a local score maximum at the previous report using the two neighboring scores. Require the original contrast and post-window mean to have cosine above 0.7. Each accepted maximum gives one instantaneous indication. Also count clusters separated by more than 10 s. Starts from this additional detector cannot be added directly to those from another method.

Block890 tests each addition to [Angle60](ANGLE_FLOOR.md). The unchanged baseline wins ties. An earlier block peak uses the original mean contrast, with the time stamp of its first post-split report as a tentative onset. The comparison uses its actual release time. The reported error is measured against the spatial projection at release, so timing error still counts. Reuse the earlier 320 development circuit stations. Draw 360 maneuvers and new measurement errors in a separate namespace. Use all 41 cases, eight profiles and both delays. The controls and shifts remain paired.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_block_contrast airwatch.test_block_trials
python -m airwatch.block_controls "$r/Block889" --until $until
python -m airwatch.block_trials "$r/Block890" --until $until
```

## Control measurements

The [Block889 table](metrics/block_889/summary.csv) contains 6,696,000 scheduled analytical reports. Each condition covers 31 simulated hours. The columns count individual peaks in the **additional rule alone**. Multiple nearby peaks can belong to one disturbance. The table also reports clusters, affected circuits, and rates per elapsed hour.

| Condition | Plain | Timed | Robust 4 | Robust 4.5 | Robust 5 | Robust 5.5 |
|---|---:|---:|---:|---:|---:|---:|
| Nominal, fast 3 m, persistent optics (each) | 0 | 0 | 0 | 0 | 0 | 0 |
| 6 m, correlation 0.9 | 1,547 | 1,087 | 3 | 0 | 0 | 0 |
| 6 m, correlation 0.975 | 1 | 1 | 0 | 0 | 0 | 0 |
| 6 m, correlation 0.65 | 5,045 | 3,675 | 51 | 4 | 1 | 0 |
| 6 m, correlation 0.4 | 1,896 | 1,310 | 3 | 0 | 0 | 0 |
| Fast 6 m with jitter | 1,956 | 1,311 | 3 | 0 | 0 | 0 |
| 3 to 6 m switches | 780 | 505 | 2 | 0 | 0 | 0 |
| Combined | 6 | 1 | 0 | 0 | 0 | 0 |
| Delay | 54 | 0 | 0 | 0 | 0 | 0 |
| Combined with delay and interruptions | 46 | 1 | 0 | 0 | 0 | 0 |

Allowing for timing eliminated the 54 nominal delay indications. It still left 3,675 peaks at intermediate correlation. Robust 4 also exceeded the 0.5 per hour goal in that setting (51/31). Robust 4.5, 5 and 5.5 stayed below it in every setting. Their largest counts were 4, 1 and 0. The controls screen the additional rules only. A combined policy needs its own full-circuit check before confirmation.

```powershell
python -m airwatch.block_report controls "$r/Block889" --publish "$r/Block889Tables"
python -m airwatch.block_report shifts "$r/Block890" --publish "$r/Block890Tables"
python -m airwatch.check_block
```

## Optional bounded receiver

```sh
python -m airwatch.receiver --events docs/examples/synthetic_tracks/squall.jsonl --id S04 --contrast
python -m unittest airwatch.test_rolling_contrast
```

The [local receiver](SOURCE_HEALTH.md) adds `reports[].contrast` only when requested. This development option keeps the angular floor and a 14-sample window with three adjacent scores. It accepts report separations of 100 to 300 ms for the window and uses the actual times. An invalid position, missing observation, changed track, link window or camera center discards its history. An eligible score is released at the confirming report. Its `split_s` is only an estimated first post-change sample. The enclosing frame supplies the decision clock, including delivery buffering.

`angle60` reports the adjusted level or supported jump. The `methods` map includes each active addition surviving the preliminary control screen. The existing jump or level takes priority over a simultaneous block response. The raw block diagnostics include the failed experimental variants for comparison. `timing_only` gives the range of discrepancies for ±250 ms along estimated apparent motion with zero added noise allowance. It is a sensitivity calculation with no statistical coverage guarantee.

The online and array implementations agreed on 1,760 eligible test windows from four intervention channels under fast and combined errors. The two [portable replays](REPLAY_CHECK.md) retained all prior outputs. The squall comparison produced one Robust 4.5 peak, at the report 5.20 s into the clip, with a split at 4.00 s and a contrast of +24.23 m right and +10.09 m up. Its minimum across the timing segment was 24.82 m. The heavy-rain example had no peak under any of the six rules. These clocks are relative to the first exposure and precede buffering.

## Image replay design

Block891 uses the same 24 recorded synthetic optical histories at 720p and the 12 paired position noise draws per clip used in Cadence836. Evaluate the online implementation with the original noise, fast 3 m noise (correlation 0.4), intermediate 6 m (0.65), slow 6 m (0.975), and a doubling of the original 3 m noise scale to 6 m precisely at the intervention. The camera observations remain fixed. This isolates changes in the reports while retaining image-based errors, dropouts and ambiguous associations. Repeated trials share images and report innovations.

Each of the 11 interventions is processed with the Angle60 reference and the three additions that cleared the preliminary control screen. Keep the earliest response and its estimated two-component vector. Compare against the transverse component of the injected spatial shift at that report. Under the mixed intervention, exclude the known timing displacement from the scoring target. Audit all available frames for the contributing optical track since the beginning of its current uninterrupted association. If the latest unique anchor is older than that segment or absent, treat the attribution as unknown unless an incorrect identity is already established. A first response with uncertain attribution cannot be replaced later.

```powershell
python -m airwatch.block_camera "$r/Cadence836" "$r/Block891" --until $until
```

## Analytical shift results

[Block890](metrics/block_890/summary.csv) has 3,122,560 comparisons across [680 stations](metrics/block_890/stations.csv). Every row includes failed and missing responses. The `accurate` endpoint requires the correct direction, at most 5 m error and release within two seconds, with a quiet matched control and prehistory.

| 25 m lateral change | Angle60 circuit | With Robust 4.5 | Angle60 maneuver | With Robust 4.5 |
|---|---:|---:|---:|---:|
| Fast 3 m | 43/320 | 90/320 | 38/360 | 56/360 |
| Nominal | 233/320 | 233/320 | 246/360 | 246/360 |
| Nominal with 200 ms sampling delay | 180/320 | 181/320 | 141/360 | 138/360 |
| Combined | 204/320 | 204/320 | 194/360 | 187/360 |

**Averaging helped with fast errors but still left most 25 m shifts unresolved at the required accuracy.** For fast 3 m error, the Robust 4.5 addition gained 47 and 18 accurate lateral responses without losing any, with median vector errors of 3.82 and 4.85 m among signed indications. A 25 m vertical change gained 69 and 74 prompt accurate responses. Neither family achieved a prompt accurate 15 m lateral response under those fast errors. The nominal totals conceal two gains and two losses on circuits and one of each on maneuvers. Simultaneous timing errors remain difficult.

The more sensitive Plain comparison reached 236 and 309 accurate lateral estimates at 25 m with fast errors. Its 5,045 indications in the 31-hour intermediate-correlation control disqualify it as a general rule. Even Robust 4 exceeded the control goal. Of the three additions surviving that screen, Robust 4.5 gained 1,442 prompt accurate responses and lost 889 across all non-control, non-radial arms. Robust 5 gained 544 and lost 558. Robust 5.5 gained 249 and lost 317. These are repeated development comparisons, with no independent confirmation. The losses motivate testing how to use measured local error without assuming that every trial has worst-case covariance.

The image summary separates `ready` (at least one post-onset position window) from `eligible` (at least one confirmed block comparison). A quiet paired control needs a post-onset position window with no early or post-onset indication. The first indication on changed input must have verified attribution and a quiet control to count as checked. Only then can it earn signed and prompt accurate credit. `block` counts first responses from the separate contrast. `exact` counts signed block decisions with the first changed packet at the selected split, excluding gradual drift. All time and error quantiles use signed cases only.

```powershell
python -m airwatch.block_camera_report "$r/Cadence836" "$r/Block891" --publish "$r/Block891Tables"
python -m airwatch.check_block_camera
```

## Why a decision missed the target

The failure analysis assigns one outcome to each first response, in this order.

1. **Control unavailable or active.** The matched unshifted run must supply a position window and remain quiet.
2. **Missing position window.** No position measurement after onset.
3. **No response.** Separate cases with no eligible contrast window (`no_peak_window`) from silence despite at least one window (`silent`). The window refers to the common support for both methods. Angle60 does not require a contrast window.
4. **Wrong or unknown attribution.** The independent simulation audit must verify the contributing track.
5. **Direction, time, error.** An opposite direction fails first. Then a delay above 2 seconds fails, even if the error also exceeds 5 m. A prompt estimate with excess error is `imprecise`. The remainder are `accurate`.

Use the per-clip table to assess how strongly the result depends on reusing a scene. The last two columns of the summary give the smallest and largest retained accurate counts when removing one of 24 clips and all 12 of its draws. Divide these by **276**. This is sensitivity to leaving out a single recording. It does not supply a confidence interval for other airports or weather.

```powershell
python -m unittest airwatch.test_block_failures
python -m airwatch.block_failures "$r/Block891" --publish "$r/FailureTables"
```

## Paired departure film

```powershell
python -m airwatch.block_film "$r" "$r/Paired894"
```

The 24-second local film shows a B737-900 departing in synthetic squall conditions. It starts two seconds into the source recording. The 1080p presentation preserves a 1280×720 sensor image. Its inset uses the current image and projects the latest available 5 Hz packets. Small differences can arise from the age of each packet. The analyzer uses the original times, including jitter. The clock measures simulation exposures without additional transport or processing latency.

The two feeds use the same 25 m rightward injection at 7 s with different fast 3 m report noise and sampling times. They were selected after reviewing the results to illustrate a hit and a miss. The chart shows the confirmed score on release. A threshold crossing alone does not qualify without a local maximum and compatible direction. The unmodified Angle60 comparison stayed silent on both runs.

* Seed 0 peaked at 4.565 against the 4.5 threshold. The extra contrast triggered 1.283 s after onset and estimated +26.71 m right and +0.63 m up. Vector error was 1.82 m against the projection at release.
* Seed 4 peaked at 4.098. Neither method responded before the end of the pass.

The closing chart reads the verified image study. The encoder checks the two archived first decisions against recomputation, matches source frames by scene time, and decodes all 720 output frames. The output folder also contains a contact sheet, chart, packet timeline and hashes. The simulation captures remain local.

## Image results

The [verified table](metrics/block_891/summary.csv) comprises 63,360 paired development comparisons from **24 synthetic recordings**, with repeated observations, shifted reports, controls and methods. Each row below scores the first 25 m lateral response over the same 288 clip and report pairs. The additional rule is Robust 4.5. See the [failure breakdown](metrics/failures_891/summary.csv) and [per-clip counts](metrics/failures_891/clips.csv).

| Report error | Accurate baseline | Accurate with addition | Gains / losses | Any response with addition | Unknown attribution |
|---|---:|---:|---:|---:|---:|
| Nominal 3 m | 183 | 181 | 0 / 2 | 200 | 12 |
| Fast 3 m | 33 | 76 | 43 / 0 | 114 | 0 |
| Intermediate 6 m | 0 | 15 | 15 / 0 | 105 | 17 |
| Slow 6 m | 161 | 155 | 1 / 7 | 200 | 36 |
| Noise doubles at onset | 91 | 91 | 1 / 1 | 239 | 50 |

For fast 3 m error, 19 clips improved, five tied and none regressed. Dropping any one recording retained 69 to 76 accurate out of 276. The median delay and error were 1.25 s and 3.71 m **among the 114 signed responses**. Of the 212 failures, 171 were silent with a contrast opportunity, three had no contrast opportunity, and 38 exceeded the error limit. The 43 gains include changes in which first estimate won. The extra rule raised the number of alerts by 42. Prompt accuracy rose from 6 to 16 of 48 on heavy rain, 13 to 31 of 120 on the light set and 14 to 29 of 120 on squalls. The heavy set contains only Diamond aircraft, so these counts cannot isolate weather effects.

With the same fast errors, neither 15 m lateral nor 10 m vertical shifts triggered a response. All 288 lateral 50 m shifts triggered, but 90 had unverified attribution, one was late and 98 were too inaccurate. That leaves **99 accurate first estimates**. A larger shift can make it harder to verify which aircraft was seen. A change directly along the line of sight remains poorly observable.

Neither method indicated a mismatch after onset on the 288 unchanged fast controls. When report noise doubled, both produced two indications on unchanged controls, one on timing alone and six on radial-only changes. These short windows cannot establish an hourly false alarm rate. Gains under rapid noise and regressions under nominal and slow noise argue against universally enabling the additional rule. The [next study](ADAPTIVE_CONTRAST.md) tests whether local measurements can help select the noise allowance.
