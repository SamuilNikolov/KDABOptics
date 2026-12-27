# How much displacement can the camera comparison support?

The [whole-episode follow-up](HISTORY_FLOOR.md) checks all releases against changing, disappearing and reversing spatial errors.

Instead of treating a 40 m apparent jump as a 40 m displacement, subtract an allowance for time and measurement error. If 12 m remain, the claim is that the true along-track shift exceeded 10 m in the indicated direction. The experiment checks both the decision to claim more than 10 m and whether even that 12 m lower limit overstated the true change.

[Full aggregate table](metrics/velocity/direction_floor.csv) · [Optical velocity comparison](VELOCITY_BIAS.md)

## What survived

For the 1% calibration target, the adaptive rule overstated at least one lower limit in **193 of 18,000** held clip and timing groups (1.07%, block SE 0.08 points). The uncertainty-only rule did so in 178 groups. Each group includes all 13 timing conditions, three arms and two horizons. For the 5% target these counts were 680 and 985. These are empirical results on reused synthetic views, without a field coverage guarantee.

At the 1% target, requiring **more than 10 m** at the revision up to 3.5 s after the initial response gives the following counts. Supported responses have the correct direction, an appropriate optical association, no overstatement and a quiet matched control at that threshold. Each condition includes 30,000 opportunities strictly above 10 m and 18,000 controls. The last column includes any excessive claim above threshold in all 36,000 shifted arms, including true shifts of exactly 10 m.

| Condition | Uncertainty alone, supported | Adaptive, supported | Adaptive control claims | Adaptive overstatements on shifted arms |
|---|---:|---:|---:|---:|
| New API delay | 2,330 | 3,036 | 0 | 0 |
| Shared delay | 2,464 | 3,454 | 0 | 3 |
| Large velocity bias | 2,547 | 3,142 | 0 | 1 |
| Older position | 2,323 | 3,053 | 0 | 6 |
| Older position and velocity bias | 2,159 | 2,771 | 2 | 32 |

For older position plus speed bias the adaptive rule gained 2.04 percentage points (paired SE 0.11). **It still supported a claim on only 9.24% of eligible shifts.** At the 5% target that rose to 11.17%, with 16 control claims and 111 excessive shifted-arm claims. A silent result carries no assurance that the reported state is accurate. Neither a lower limit nor a point estimate identifies why the discrepancy occurred.

## Calibration

Each rule subtracts a budget and a fitted multiple of a scale from the absolute estimate, floors the result at zero and retains the direction. An inactive detector contributes no claim. The first observation and its later update are evaluated separately. No later information enters the first limit.

| Rule | Budget | Scale | Estimate |
|---|---|---|---|
| sigma | 0 | Fitted standard error with a 0.5 m floor | Raw |
| constant | 0 | 1 m | Raw |
| clock | 0 | Speed with an 8 m/s floor, multiplied by one second | Raw |
| age | 750 ms of travel | Same as sigma | Raw |
| adaptive | 750 ms of travel | Same as sigma | Frozen cautious velocity correction, abstaining on a sign reversal |

In calibration, give each estimate credit only for the true shift in its direction. Credit is zero before onset, on the wrong link, for wrong directions and on controls. Subtract this credit and the budget from the absolute estimate, divide by the scale and take the maximum within each clip and timing group. Sort the 9,000 maxima, including silent groups, and take rank ceil(9001 × (1 − target)), bounded below by zero. At the 1% target the adaptive rule subtracts 750 ms of travel plus 0.942 fitted standard errors. At 5% the travel allowance alone sufficed on calibration.

Use Forward indices [1800,2700) for calibration and [2700,4500) for evaluation. This is a secondary analysis of existing timing draws using the same ten camera clips. Each of 100 held blocks crosses six sizes and three relative timings. Standard errors reflect differences across blocks, conditional on these clips and this simulator. The checkpoints used here completed between 23:48:39 and 00:49:05 UTC across December 26–27, 2026, about 60 minutes of elapsed laptop time. The two partitions contain 1,053,000 replay arms of up to 16 simulated seconds each.

```powershell
python -m airwatch.direction_floor_results Results/Recognition/weather/Forward10 floor.csv
python -m unittest airwatch.test_direction_floor
```

Use a local [Forward study](../airwatch/forward_run.py) archive with at least 4,500 completed checkpoints. The report reads completed files only.
