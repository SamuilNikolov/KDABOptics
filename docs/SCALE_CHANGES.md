# A discontinuity in measurement quality

The [combined controls](ADAPTIVE_CONTRAST.md) failed their episode-rate target when the simulated measurement error doubled. All 18 baseline starts involved a fitted jump near the switch. Test a specific alternative explanation before accepting that **short jump**. The sustained level and longer-window contrast are separate sources of evidence.

Given the observed optical residual mean `b` over the six samples before a candidate jump and its two-component jump estimate `d`, minimize `||d − a b||` for `−0.5 ≤ a ≤ 1`. This allows for a scale factor between half and double on the preceding residual. Six observed samples are available even before the first nine-point fit. The pre-change residual includes camera and timing errors, and the latent report error can change across the split. A scale change need not follow this model. An actual displacement aligned with the preceding residual can be suppressed. Compare both effects.

Keep Angle60 as the reference. Test 8, 10 and 12 m minimum unexplained jumps, alongside simple raw optical jump floors of 12 and 15 m. Apply to the latest eligible jump in the current baseline, with no retrospective rescue of a different candidate. If this jump is discarded, keep the sustained Angle60 level if present, otherwise evaluate a simultaneous block response. Retain Strict5 and Cautious14 as separate block additions. Test both a guarded jump alone and the combinations. Keep the same first-report clock and the original estimates. All these comparisons are development.

Controls should include the earlier scale transition, off-grid 6 m correlations, timing changes, and a new transition between independent error histories. The last is important because a receiver reacquiring a fix may change its bias in an arbitrary direction. Simulate both independent replacements at constant 6 m noise and a scale change with replacement. These are nuisance conditions with no artificial spatial displacement. A change in the recorded position errors is still a real disagreement. The term false alarm means a response without the intended simulated displacement.

Keep every transition in the denominator. Include altered sensor seeds, and record counts and fractions separately for each profile. Compare against 0.5 episode starts per simulated hour and 0.1% active measured samples. When no rule qualifies, report the failure and distinguish the difficult replacement tests from the earlier controls. Do not claim the repeated circuits are real operating hours.

## Specification and diagnostic replay

Scale897 uses 36 repeats on each of five circuits, 37.2 hours per condition. Use the earlier development simulators with repeat indices starting at 6000. The three independent replacement arms alternate every 30 seconds between two independent 0.9-correlation processes. They share nominal bearings and the same normalized errors, with scales of 3 m, 6 m, or 3 m followed by 6 m. For each start give priority to a jump, then a sustained level, then a block. The 18 variants share controls, with no claim of independent trials.

On the **selected** Adaptive892 circuits with previous baseline starts during scale switches, raw jump floors of 12 and 15 m retained seven and two starts. The scale explanation with 8, 10 and 12 m thresholds retained five, one and zero. Selection precludes interpreting these counts as rates. A pilot DA62 circuit under the independent replacement condition triggered two starts even with the 10 m guard. This motivates testing the harder setting despite its absence from earlier benchmarks.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_scale_changes
python -m airwatch.scale_controls "$r/Scale897" --until $until
```

## First-response sensitivity

Scale898 tests the same 18 policies on 680 development stations with new measurement draws, new maneuver geometry and repeated circuits. Keep the 41 interventions and the simultaneous onset delay of either 0 or 200 ms. Profiles cover nominal, fast, 6 m intermediate correlations of 0.65 and 0.8, slow, switching, combined, and two independent error replacements. For replacements draw an independent stationary 6 m error beginning at onset. Use either 3 m or 6 m stationary errors before the change, with correlation 0.9 throughout. Both the shifted inputs and their unchanged controls share that replacement.

Compare first decisions against the unguarded version of each block branch as well as the unmodified Angle60. A guard can delay the original fitted jump or replace it with another source on the same packet. The source code 1 denotes a jump, 2 a level, and 3 a block. Keep the original estimate each branch supplied. Re-estimation improvements from Refit895 must be reported separately.

```powershell
python -m unittest airwatch.test_scale_trials
python -m airwatch.scale_trials "$r/Scale898" --until $until
```

## Reporting

```powershell
python -m airwatch.transition_report controls "$r/Scale897" --publish "$r/Scale897Tables"
python -m airwatch.transition_report shifts "$r/Scale898" --publish "$r/Scale898Tables"
python -m unittest airwatch.test_transition_report
python -m airwatch.check_transition
```

The paired columns with `base` in their names compare to Angle60 alone. Those with `same` compare to the corresponding unguarded policy with the same additional block. Counts of starts can rise if a guard breaks one episode into several. The nesting check therefore uses the number of active packets. Support includes the full schedule for hourly rates, with measured packets as the denominator for active fractions. The station comparisons include silent cases. Quantiles use only signed responses with a quiet matched control and prehistory.
