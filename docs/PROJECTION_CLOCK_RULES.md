# Which part of the comparison requires a second view?

The target tracker uses one camera. In the main comparison, the report age estimate comes from analytical stereo observations of **other** aircraft. Replacing that estimate with the known 500 ms simulation setting changed the forward count by just six on a common set of windows. It changed **128 individual decisions**. Using receipt time instead lost 669 of 818 forward warnings and gained none on the same set. A rightward displacement still produced more new warnings than an equal forward displacement on every passage under all three timing rules.

[Plan](PROJECTION_CLOCK_RULES_PLAN.md) · [Joint frequencies](metrics/projection_clock_rules.csv) · [Passage totals](metrics/projection_clock_direction.csv) · [Replay](../airwatch/projection_clock_rules_study.py) · [Public calculation](../airwatch/projection_clock_rules.py) · [Tests](../airwatch/test_projection_clock_rules.py)

## What changes between the three comparisons?

The estimated correction uses other aircraft and excludes the target from [delay estimation](PROJECTION_CLOCK_AUDIT.md). The fixed correction subtracts 500 ms from every receipt. This is the known nominal age in the simulator, with the ±50 ms jitter still unknown. The receipt rule subtracts nothing. None of the three supplies the exact position epoch. Each rule uses the same previously selected target track and simulated positions. Timing can change the contributing frames and reports.

We examined 15,840 scheduled windows over 55 renderings of nine development passages. At least one rule lacked a usable comparison in 4,777 windows. Of 11,063 usable under all three rules, 521 differed in which reports contributed. The remaining 10,542 windows supplied identical report indices under every rule, including the control and both 25 m displacements. Among these, 9,385 had quiet controls under all three rules.

| Exposure request | Usable of 15,840 | Control warnings of 10,542 matched | New forward warnings of 9,385 quiet | New rightward warnings of 9,385 quiet |
|---|---:|---:|---:|---:|
| Estimated age | 11,102 | 671 | 818 | 9,385 |
| Fixed 500 ms | 11,086 | 655 | 824 | 9,385 |
| Receipt time | 11,112 | 1,104 | 149 | 9,385 |

Each row uses three different denominators. In particular, 671 is the control count using estimated age after matching the timing rules. The [full comparison](REPORT_PROJECTION.md) had 756 warnings in 11,102 usable controls. Requiring quiet controls under all rules changes the population again. The matched forward counts cannot replace the original 920, 943 and 199 on each rule's own support.

## Which forward warnings changed?

| Comparison with estimated age | Both warned | Estimated age only | Alternative only | Neither warned |
|---|---:|---:|---:|---:|
| Fixed 500 ms | 757 | 61 | 67 | 8,500 |
| Receipt time | 149 | 669 | 0 | 8,567 |

The fixed correction preserved 757 of 818 forward events. Its 67 gains nearly canceled its 61 losses. The receipt rule compares the earlier reported position with a later image. On approach this can offset a forward displacement. These counts describe the selected observations and do not establish that the camera recovered the report age.

All nine passages contributed to the common quiet set. On each passage and for each rule the rightward count exceeded the forward count. The directional ordering in this experiment therefore survives removal of the stereo timing estimate. The fixed correction benefits from a known simulation parameter. The receipt comparison retains more unshifted warnings on matched reports. Neither result establishes the quality of a one-camera timing estimate at the airport.

## Reproduction

Run `python -B -S -m airwatch.projection_clock_rules` to reconstruct the two tables. The command checks each timing rule against the [original marginal counts](metrics/report_projection.csv). Run `python -B -S -m unittest airwatch.test_projection_clock_rules` for the paired totals and malformed input tests.

Each row of the frequency table groups windows with the same availability and decisions. In the `usable`, `control`, `forward` and `right` columns, a value combines weights of 1 for the estimated delay, 2 for the fixed correction and 4 for receipt time. For example, 3 marks the first two rules. A zero warning bit is a quiet decision only when the corresponding availability bit is set. The `same` column requires both usability and identical contributing reports under every rule. The passage histogram counts how many passages share the same quiet, forward and rightward totals under each timing rule.

With the original private archive and NumPy, run `python -B -m airwatch.projection_clock_rules_study Results/report-projection.sqlite Results/clock-check` with a fresh destination. The replay verifies exposure availability, image bounds, the report indices entering each mean and the implementation versions. An independent enumeration compares literal receipt indices and scalar residual norms against the vectorized decisions. Repeated runs reproduced both aggregate files byte for byte.
