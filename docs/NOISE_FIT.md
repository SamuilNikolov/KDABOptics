# Fitting error correlation from the released history

[Precision914](STEP_RESULTS.md) found that a fixed covariance mixture improved prompt accuracy by less than half a percentage point. A fast error process made the pre-change discrepancy less useful. A persistent error made it essential. Here we test whether 18 released packets hold enough information to adjust the **estimate** without changing any decisions, releases or controls.

## Candidate measurements

Use the existing report-derived split and the right and up optical residuals. Fit error models using the measured ENU report history and its timestamps. Each model has a time covariance for a single coordinate. Calibrate no parameter from the true aircraft, intervention, geometry, clock offset or profile. The small covariance library covers known simulation settings. A different error process in field data is a material risk.

1. Five stationary working models use (standard deviation in m, correlation per 200 ms) pairs of (3, 0.4), (3, 0.9), (6, 0.65), (6, 0.9), (6, 0.975).
2. Three alternatives have correlation 0.9. A 3 to 6 m transition either retains the old standardized process or switches to an independent one. A final case switches between two independent 6 m processes. The transition coincides with the estimated split.
3. For each, remove a quadratic trajectory plus a step in all three report coordinates. Use the restricted Gaussian likelihood. Weight models by the exponential of minus half their relative deviance with equal working prior weights. This uses the entire **already released** history and a selected split. The weights are diagnostics, not calibrated posterior probabilities. A change in source can be intrinsically hard to identify once an unknown step is allowed.
4. For the optical fit add a common offset with 2 m standard deviation and a diagonal angular error term corresponding to 0.02° at each reported range. Use the [fixed-split formula](STEP_PRECISION.md). Compare the model with the best likelihood, a likelihood-weighted average of fitted vectors, and a fit using the likelihood-weighted average covariance. Also fit the equal covariance average as a control.
5. Separately account for the measured exposure lag. Approximate the optical direction at the report stamp by interpolating the current and preceding directions and renormalizing. Keep the first direction unchanged. Report the corrected weighted vector and the corrected equal covariance fit. This only compensates for the known exposure clock difference. It cannot correct unknown delays in the feed.

Use the same paired Gate902 development opportunities, component error definitions, unchanged levels and control requirements as Precision914. Require identical outcomes for Linked and the earlier four-model Mixture. Report all candidates and losses. Withhold a step for missing support or a malformed time series. Do not substitute an estimator selectively using hidden information. Confirm904 is excluded from fitting and tuning. No method replaces the frozen policy.

## Reproduction

```powershell
$r = "Results/Recognition/weather"
python -m unittest airwatch.test_noise_fit airwatch.test_noise_report
python -m airwatch.noise_report --source "$r/Gate902" --publish "$r/Noise915Tables"
python -m airwatch.noise_report
```

The first command includes a dense Gaussian likelihood check after independent orthogonal projection of the trajectory and step. Publishing verifies the exact earlier receipt digest and both reference estimates. The final command checks committed summaries. All step error quantiles include incorrect directions and use every released step with quiet matched history and control. Gained and lost counts are relative to Linked.
