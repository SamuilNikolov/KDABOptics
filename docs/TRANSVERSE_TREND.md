# Measuring a growing optical discrepancy

A reported position can move away from the image gradually. The near-term question is how fast the difference is changing, in metres per second across the sightline. This differs from checking a [reported velocity field](VELOCITY_SCALE.md). It also differs from trying to [estimate the size of a sudden step](REPORT_STEPS.md).

## Local measurement

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.delivery_replay "$r/SingleOffset835" --profile prompt --seed 0 --output "$r/trend-input.jsonl"
python -m airwatch.trend_stream --events "$r/trend-input.jsonl" --id S04 --duration 6 --hold-ms 250
```

The default window is eight seconds. The example uses six. The command reads the same ordered, linked two-second optical fits as the [component monitor](HEIGHT_PROFILE.md). A fit centered on the final report requires another second of exposures. Report gaps, invalid positions, missing fits and changes of camera or link restart history. Consult the decision time and support status before interpreting results.

The two values in `rate_mps` are rightward and upward rates of change of the projected report residual. The basis follows the observed aircraft, so a constant geographical offset may produce a changing residual. A sudden jump also produces a slope while it crosses the window. No aircraft velocity metadata enters the estimate.

Each fit uses ordinary least squares with a free intercept. The uncertainty model projects isotropic 3 m report noise with 0.9 correlation per 200 ms into the moving frame at each sample. It includes angular noise and a shared alignment bias. The largest covariance eigenvalue defines the variance used in both directions. A radius of four times the resulting scale is a development setting. Overlapping optical fits, clock linearization and unknown depth limit this model.

## Can a timing error explain the change?

A finite difference of measured rays gives a local direction derivative. Multiply by distance inferred from each report to approximate apparent transverse speed. The slope weights turn a sequence of time offsets into a possible rate error. Each result includes three clock models with a default ±250 ms allowance.

- **Common** allows one offset throughout. The admissible rate errors form a line segment.
- **Step** allows one unknown switch between two offsets. For each projection direction the worst possible error is the largest sum of absolute prefix and suffix contributions over all split times, multiplied by the allowance.
- **Variable** lets every packet have its own offset. Sum the absolute projected contributions and scale by the allowance.

For the last two models the program checks 32 projection axes. The largest residual beyond those supports and the noise radius is a conservative lower bound in the linearized model. A zero bound is inconclusive. The fields in `intervals` are single-window diagnostics, without persistence or an operational alert threshold.

The [long drift protocol](DRIFT.md) compares this signal with a rolling position test, including error at first alert and the extra time needed to measure small changes.

## Reproduction checks

On the A320neo example, all 80 CLI records matched the in-memory implementation. There were 39 six-second estimates. The common, step and variable timing models excluded zero in 21, 18 and 18 overlapping windows respectively. At 10.4 seconds the fitted slope was approximately (+0.01, −0.03) m/s although the large position discrepancy was still present. This illustrates why a rate check alone cannot replace an offset monitor.

An exploratory analytical pilot used 40 development stations, one report draw per station, matched noise and 5 Hz sampled reports. A response needed two successive scores above four within nine seconds. With an eight-second fit, allowing one clock change removed four responses to a pure 200 ms timing step. It reduced responses to a 2 m/s transverse drift from 13 to six. The existing nominal position monitor caught 23 and adding the guarded trend recovered no extra cases. These were independent simulated bearings paired at the next exposure, distinct from the smoothed camera fits in the local CLI. Keep trend as a diagnostic pending longer measurements.
