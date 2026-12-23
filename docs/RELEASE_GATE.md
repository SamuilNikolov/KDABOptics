# Deciding when to report a quantitative discrepancy

The [noise replacement controls](SCALE_CHANGES.md) show that several short detectors can be fooled by the same abrupt change in measurement error. Suppressing only the short jump cannot manage the block starts. A large estimated change can also result from a negative pre-change bias followed by a positive post-change bias. Test whether an independently computed *current* disagreement must also be large enough to release a step estimate.

## Proposed development rules

Use Angle60 plus Strict5 as the initial candidate stream, without a jump magnitude floor. Leave sustained two-vote level indications available even if a step cannot be fitted. They protect against persistent changes and a pre-existing offset. Label the level estimate separately and do not treat its rolling mean as the magnitude of an abrupt step. The remaining decisions come from short jumps and block peaks.

At a short indication, fit the last 18 linked samples using [Linked](ONSET_REFIT.md). Define the following two magnitudes.

1. The timing-adjusted magnitude of the optical change is the minimum over ±250 ms of estimated apparent motion.
2. The current disagreement is the norm of the mean of the last three optical residuals in local tangent axes. It cannot use points after the current decision. Use the same velocity segment to test a timing-adjusted version, while retaining the raw version for comparison.

Test individual floors and joint gates, tracking both the reduction in false starts and the loss of correctly quantified small signals. An alert suppressed by a gate can be reported on a later eligible sample. Always count elapsed time from the actual intervention to that later release. Evaluate the current estimate at that release with no use of the truth to set a split or choose a method. Keep historical, synthetic camera and analytical control studies distinct. No claim is made about the physical cause.

Preliminary grid for the additional study

* Baseline Angle60 and Angle60 with Strict5 or Cautious14. Preserve the original outputs as comparisons.
* On short indications with an 18-sample linked history, test 12, 15, 18 and 21 m timing-adjusted change floors alone, and the same four on the current disagreement alone. Include paired 12+12, 15+12 and 15+15 m floors. Compare current magnitude both with and without timing adjustment.
* Compare the same kinds of measures with Cautious14 if computationally practical. If neither branch can retain sensitivity with acceptable control episodes, treat a smaller unexplained discrepancy as provisional evidence only. No eligible visual state means abstention.
* Record episode starts and active fractions for every condition, including independent reset controls. Keep separate metrics for weak 10–15 m, target 25 m, large and radial-only shifts. Confirm the ranking on new data only after selecting a specific rule, locking its protocol and recording all failed screens.

## Frozen development grid

Gate901 includes 40 repeats of five circuits per setting, or 41⅓ simulated hours. Use 15 profiles with new repeat indices starting at 20,000 relative to Scale897. The first 11 settings match its controls, including the three independent replacement challenges. Also include fast 3 m, 6 m with 0.9 correlation, slow 6 m and persistent bearing error. No report comparisons are dropped when a control causes a false indication.

Gate902 uses 680 paired stations in a separate development namespace, new maneuver draws, repeated circuit geometry and new measurement draws including the independent replacements. Use the nine Scale898 profiles, both delays, lateral and vertical steps from 10 to 100 m, oblique, sloped, east, north, forward and radial changes, two ramps and the unchanged control. Each station has all 41 methods. Method names indicate the branch, then the release rule. The three original baselines use their earlier estimates. Each additional branch also has a refit comparator without magnitude requirements that still requires 18 reports. For instance, `strict5_timed15x12` requires 15 m change and 12 m current residual after timing adjustment. `strict5_raw15` requires 15 m current residual only, before timing adjustment. The fitted change, whenever required, uses the timing adjustment.

When a valid jump and sustained level coincide, a qualifying jump wins. Otherwise the level wins over a block. Keep the level's rolling estimate in that case. Test an earlier response against the instantaneous transverse target at release. The truth is withheld from candidate generation, gating and estimation.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_release_gate
python -m airwatch.gate_controls "$r/Gate901" --until $until
python -m airwatch.gate_trials "$r/Gate902" --until $until
```

## Candidate ranking before the full development results

Require worst pooled circuit episode rate ≤0.5 per simulated hour across the 15 profiles, worst active fraction ≤0.001, and worst radial-only raw response fraction ≤0.05 across both station families, profiles and timing conditions. Compare all 38 refit alternatives to Angle60. Among qualifying alternatives, first maximize prompt accuracy summed over 25 m lateral, vertical, oblique and sloped changes, both families, both timing arms and all profiles. Then maximize the corresponding 15 m lateral and vertical total, then minimize the worst control rate, then break ties lexically. If none qualifies, sort first by smallest worst limit ratio and flag the failure. This is a development ranking. It does not establish a field false-alarm rate, a likelihood of deliberate manipulation or a claim that the winning variant is superior on independent measurements.

## Reproduction and verification

```powershell
python -m unittest airwatch.test_gate_report airwatch.test_gate_selection
python -m airwatch.gate_report controls "$r/Gate901" --publish "$r/Gate901Tables"
python -m airwatch.gate_report shifts "$r/Gate902" --publish "$r/Gate902Tables"
python -m airwatch.check_gate
python -m airwatch.gate_selection
```

The last two commands read the committed tables under `docs/metrics/gate_901` and `docs/metrics/gate_902`. The verifier checks table hashes, inventories, every scheduled denominator, source partitions, paired gains and losses, and subgroup aggregation. Ranking uses exact fractions of counts before converting to decimals for display. A limit ratio of exactly one qualifies.

## Optional packet replay

```sh
python -m unittest airwatch.test_gate_stream
python -m airwatch.receiver --gate strict5_timed15x12 --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m airwatch.receiver --gate strict5_timed15x12 --id A --events docs/examples/synthetic_tracks/heavy.jsonl
```

This example is a specific development alternative. The flag enables the ordinary contrast comparison as well. It leaves previous receiver outputs in place. The new `reports[].gate` record contains the policy, measurement status and indication flag. On a short candidate it records whether the linked history was long enough, and when measurable, the step size after the clock allowance, the current magnitude and the floor decision. A surviving response gives its source and a signed optical vector in meters. A rejected step can still have a sustained `rolling_mean`. A link gap discards the history. Inspect the parent report's support before using any estimate. A surviving historical link can be ambiguous.

The online screening window holds at most 31 packets, excluding the confirming packet from the covariance fit. The linked estimate uses the last 18 including confirmation. Tests compared four selected alternatives with the array implementation across 1,500 packets per alternative and exercised silence, jumps, levels and blocks. Neither the new estimate nor its gate changes the existing [first-indication ranges](CONDITIONAL_COVERAGE.md). Those remain tied to Robust 4.5.

In the synthetic squall replay the example's first release estimated (+24.89, +10.37) m, with minimum timing-adjusted step 25.54 m. The heavy-rain radial case stayed silent. The combined CLI with `--bounds` retained all previous outputs across 80 reports each. Median local processing times for five alternating repetitions after one warm-up were 222 to 241 ms for the complete squall replay, and 270 to 293 ms for heavy rain, from base to this gate. These timings use preloaded camera observations in memory and include association. They exclude rendering, detection, file reads, process startup and JSON output. Other studies were running during the measurement.

## Full-circuit controls

[Gate901](metrics/gate_901/summary.csv) reconciled 11,160,000 scheduled reports. Each profile has 41⅓ simulated hours across 200 repeated circuits. A profile fails the observed episode screen at 21 starts. Eleven of the 38 refit alternatives cleared both full-circuit limits across all 15 profiles. No rule exceeded the 0.1% active threshold. This is only the control portion of the development ranking.

| Policy | Error doubled | Independent 6 m | Independent 3 and 6 m | Worst starts/hour |
|---|---:|---:|---:|---:|
| Angle60 | 17 | 38 | 63 | 1.524 |
| Strict5 | 17 | 45 | 66 | 1.597 |
| Cautious14 | 17 | 64 | 78 | 1.887 |
| Strict5 step 15 | 0 | 38 | 33 | 0.919 |
| Strict5 timed 15 + 12 | 0 | 24 | 25 | 0.605 |
| Strict5 timed 15 + 15 | 0 | 14 | 15 | 0.363 |
| Strict5 timed 18 | 5 | 5 | 8 | 0.194 |
| Cautious14 timed 18 | 5 | 10 | 9 | 0.242 |

The explicit CLI example above missed the episode limit under both independent replacements. Requiring a 15 m timing-adjusted current residual alongside the 15 m step instead cleared both controls with Strict5. The 18 m current-only floor suppressed even more independent replacement starts but retained five indications when the same error doubled. These are simulated measurement discontinuities without an added spatial shift. They are not observed receiver failure frequencies.

## Selection result

[Gate902](metrics/gate_902/summary.csv) reconciled 9,534,960 comparisons of 41 methods on 680 development stations. Eleven alternatives cleared all three screens. The locked ranking selected **`cautious14_raw18`**, which requires an 18 m current residual without timing adjustment on a jump or block. A short indication still requires the linked history. The sustained test remains separate.

Its worst observed control rate was 12 starts in 41⅓ simulated hours (0.290/h) during independent 6 m replacement, split evenly between jumps and blocks. Independent 3 and 6 m replacement produced 11, the same error doubling six, and the 6 m profile at 0.8 correlation two. All other profiles had zero. The maximum active fraction was 0.00283%. The highest radial-only indication fraction was 2.78%.

| Intervention group | Scheduled per policy | Angle60 | Cautious14 | Selected gate |
|---|---:|---:|---:|---:|
| 10 m lateral and vertical | 24,480 | 714 | 704 | 270 |
| 15 m lateral and vertical | 24,480 | 3,475 | 3,628 | 2,156 |
| 25 m lateral and vertical | 24,480 | 7,135 | 8,074 | 9,265 |
| 25 m lateral, vertical, sloped and oblique | 48,960 | 12,956 | 14,325 | 15,871 |
| 50 m lateral and vertical | 24,480 | 10,140 | 10,178 | 12,246 |
| 100 m lateral and vertical | 24,480 | 10,162 | 10,162 | 12,164 |

These counts require prompt accurate measurements. On the four-axis 25 m target the selected gate had 30,050 raw indications and achieved 15,871 qualifying estimates (32.4%). It gained 4,957 and lost 2,042 against Angle60, including timing and replacement challenges. The net improvement includes the changed estimator. The 25 m lateral subset without added delay rose from 498 to 539 of 680 under nominal error and from 72 to 216 under fast error. The moderate 6 m case rose from zero to 82, still only 12.1%.

This selection favors the predeclared 25 m objective at a substantial cost on small changes. These are repeated analytical development comparisons. Re-evaluate once using the [new confirmation design](RELEASE_CONFIRMATION.md). To reproduce the selected live comparison use `--gate cautious14_raw18` in place of the earlier CLI example.
