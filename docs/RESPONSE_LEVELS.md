# What discrepancy size can we measure consistently?

This is a **secondary analysis** of the analytical release comparison. Defined while the new station replay was running and before viewing its results, it does not alter the [locked comparison](RELEASE_CONFIRMATION.md) or create a new test set.

Use both station families, all nine profiles, both timing settings and the lateral and vertical changes of 10, 15, 25, 50 and 100 m. Compare the original Angle60 to the gate selected on development data. Keep every scheduled station in the denominator. Evaluate three outcomes at the **first** indication.

1. A directionally correct response with quiet history and matched control. The dot product must be positive with the true observable target. An error just under 90° can pass this criterion.
2. The same response by two seconds after onset.
3. A response meeting the second criterion with Euclidean error at most 5 m on the two transverse components.

For each outcome give the smallest **tested** shift reaching 90% of scheduled stations at that and every larger tested shift. A blank means the tested grid never sustains that rate. Do not interpolate between measurements or extrapolate beyond 100 m. Record reversals in counts as shifts grow. A sensor may reliably establish a discrepancy without estimating even its observable part to within 5 m.

Give both observed levels and levels supported by simultaneous one-sided bounds. There are 2 families × 9 profiles × 2 timings × 2 directions × 5 magnitudes × 2 methods × 3 outcomes = 2,160 fractions. For each one, invert the lower Bernoulli Chernoff tail at 0.05/2160 as in [the station comparison](RELEASE_CONFIRMATION.md). The union bound permits complete dependence across settings, sizes, outcomes and methods. It still requires independent draws across stations within each fraction. Each fraction refers to the average over that scheduled geometry distribution. No guarantee applies to another site, weather, visual association, matched control quality or detector implementation.

For the 25 m case also separate losses into no raw response, a raw indication without a clean correct sign, a correct sign later than two seconds, and a timely correct sign with error over 5 m. A raw indication can lose credit because of contamination in either history or control. The aggregate table cannot further isolate those causes.

The optional development preview uses Gate902 to check the calculations. Its selection-dependent results cannot support an inference claim. Only the completed, verified Confirm904 archive enters the secondary report. The new summaries must be reproducible using the standard library and committed CSVs.

## Reproduce

```sh
python -m unittest airwatch.test_response_levels
python -m airwatch.response_levels --preview
python -m airwatch.response_levels
```

The last command verifies the secondary table by recomputing it from Confirm904. Pass `--publish <new-file.csv>` for a fresh export. `observed_m` uses the measured fraction. `supported_m` uses the simultaneous lower bound. The five loss and success columns are for 25 m. Signed, prompt and accurate counts and lower bounds are also given individually for each size.

## Findings on the frozen receiver

![Success rates over nominal, timing and noise settings](metrics/response_913.png)

The [reconciled table](metrics/response_913.csv) contains 72 grids per policy. Each grid follows one direction in one trajectory family under one noise and timing condition. Within a grid, the same stations contribute to all five sizes.

* The selected policy cleared the simultaneous 90% lower bound for a timely **direction** by a 50 m shift in all 72 grids. Six already cleared it at 25 m. This pertains to lateral and vertical perturbations only.
* Requiring a timely **vector within 5 m** left just seven grids clearing 90% anywhere. The first supported size was 25 m in one, 50 m in five and 100 m in one. The remaining 65 had no supported size through 100 m. The original Angle60 had none.
* With nominal errors and no extra delay, that accuracy threshold was supported at 50 m lateral in both families, 50 m vertical on circuits and 25 m vertical on turning passes. At 25 m vertical on circuits, observed success was 1,482/1,600 (92.6%) and the simultaneous lower bound still fell short of 90%.

Two 25 m lateral conditions illustrate different failure mechanisms. In fast noise, 1,112 of 1,620 turning passes had no indication at all. Seventy-eight had timely but inaccurate estimates, leaving 430 successes. During simultaneous measurement source and scale change, 437 were silent, three failed the clean direction test, nine were late, 807 missed on precision and 364 succeeded. Lowering a detection threshold can only address some of those failures. These analytical outcomes assume a previously established correspondence. They do not quantify a real camera's probability of finding or identifying the aircraft.

Run `python -m airwatch.response_figure <new-output.png>` to regenerate the figure. The table is verified against the [prospective results](CONFIRM_RESULTS.md) before drawing.
