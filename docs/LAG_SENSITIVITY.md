# How well must a change in timestamp alignment be known?

The [motion comparison](MOTION_FIT_RESULTS.md) lost thousands of timely measurements when the reported state became 200 ms older. Can independent information about that timing change help? The question is about quantifying an **already released change**. This development analysis does not improve detection, fix incorrect associations, infer a clock change or learn the intervention time.

A positive lag change means that the reported state became older relative to the optical observation. For an apparent transverse velocity **v**, the estimated report minus visual change **x** then contains a component approximately equal to −lag × **v**. Add the assumed increase in lag times **v** to the Persistent step vector. Estimate **v** from the [Linked](ONSET_REFIT.md) quadratic fit to observed optical directions, differentiated at the fitted split and scaled by average reported range. The method can be biased by depth errors, rapid motion or a bad split. A constant transport delay with accurate measurement timestamps does not call for this correction.

## Analysis

Use all 680 Gate902 development histories from [Motion916](MOTION_FIT_RESULTS.md). Preserve every first release and the original vectors on sustained levels. Generate a bank of signed lag assumptions from −100 to +300 ms including zero on every measured step. This uses the same 18 records and does not consult the simulator. Only after estimation, group results by **assumption minus actual added lag**. Compare offsets of ±25, ±50, ±100 and 0 ms around each of the two simulated delays. Include 0 and 200 ms assumed lag in both conditions to expose the risk of assuming the wrong change.

The exact-lag result is a sensitivity reference requiring perfect external timing information. The zero-assumption result must match the original Persistent outcomes exactly. Check both earlier methods and report paired gains and losses relative to no correction. As before, each accurate response requires a quiet prehistory and matching control, a correctly directed first response in two seconds and a transverse error of at most 5 m. Retain all interventions in the denominator. The median and 95th percentile errors describe the quiet step releases, including late or misdirected responses. The same stations contribute to multiple comparisons.

This is a repeat analysis on analytical bearings. Timing metadata must come from an independent source. Choosing a timing correction to minimize an apparent discrepancy would hide spatial changes aligned with motion.

## Reproduction

With the 680 original job receipts locally available, choose a fresh output directory. The final command verifies the published tables without those receipts.

```powershell
python -m unittest airwatch.test_lag_sensitivity
python -m airwatch.lag_report --source Results/Recognition/weather/Gate902 --publish Results/Lag918
python -m airwatch.lag_report
```
