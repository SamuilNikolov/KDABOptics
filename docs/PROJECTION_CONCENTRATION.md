# Concentration of warnings across simulated recordings

**Five recordings supplied 391 of the 756 unshifted warnings (51.72%) from 1,317 of the 11,102 usable controls (11.86%).** Six recordings supplied 519 of the 920 new forward warnings (56.41%) from 1,442 of the 10,346 quiet controls (13.94%). The two selections were made separately. When the reports were redrawn, the same sets of recordings still contributed 48.78% and 51.88% of the respective counts.

[Analysis plan](PROJECTION_CONCENTRATION_PLAN.md) · [Count frequencies](metrics/projection_concentration_histogram.csv) · [Selected and remaining groups](metrics/projection_concentration_counts.csv) · [Calculation](../airwatch/projection_concentration.py) · [Tests](../airwatch/test_projection_concentration.py)

## What was counted

The comparison uses Guarded selection, estimated report age, no added delay and a threshold of five. Each of 55 recordings contributes three blocks of four scheduled receipts. Each block is reused in 96 histories. The same history can occur across recordings of a passage. The exact exposures may differ across histories. Fifteen recordings were withheld because the leading optical tracks tied. We kept these recordings in the frequency counts with zero usable windows.

* **Control** counts unshifted warnings among usable windows.
* **Forward** and **right** count new warnings after a 25 m shift in the indicated direction among quiet usable controls with identical contributing reports.
* **Excess** counts windows that warned only for the rightward shift among those same controls. No window warned for the forward shift alone. The count therefore equals the difference between the two new warning counts.

For each row, order groups by their original event counts from highest to lowest. The minimum is the first rank at which the cumulative count reaches half the total. Keep all groups tied at that rank. For example, 19 recordings suffice for half of the new rightward warnings, but 25 enter the calculation after ties. Divide events in the selected groups by all events, and separately divide their eligible windows by all eligible windows. The last two columns give these percentages in that order. The last column pools 64 further draws of the reports with group membership fixed.

| Unit | Event | Contributing | Largest count | Minimum | With ties | Selected events | Original shares (%) | Repeat shares (%) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| passage | control | 9/9 | 192 | 3 | 3 | 430/756 | 56.88 / 19.56 | 61.26 / 19.55 |
| passage | forward | 9/9 | 280 | 2 | 2 | 484/920 | 52.61 / 14.11 | 46.52 / 14.00 |
| passage | right | 9/9 | 2823 | 2 | 2 | 5565/10346 | 53.79 / 53.79 | 53.94 / 53.94 |
| passage | excess | 9/9 | 2819 | 2 | 2 | 5527/9426 | 58.64 / 53.79 | 59.20 / 53.94 |
| recording | control | 32/55 | 189 | 5 | 5 | 391/756 | 51.72 / 11.86 | 48.78 / 11.89 |
| recording | forward | 33/55 | 100 | 6 | 6 | 519/920 | 56.41 / 13.94 | 51.88 / 13.77 |
| recording | right | 40/55 | 284 | 19 | 25 | 6959/10346 | 67.26 / 67.26 | 67.46 / 67.46 |
| recording | excess | 40/55 | 284 | 17 | 17 | 4738/9426 | 50.27 / 46.06 | 50.31 / 45.88 |
| block | control | 86/165 | 94 | 13 | 13 | 384/756 | 50.79 / 11.05 | 48.00 / 11.03 |
| block | forward | 66/165 | 45 | 13 | 15 | 513/920 | 55.76 / 11.68 | 50.33 / 11.20 |
| block | right | 117/165 | 96 | 56 | 58 | 5437/10346 | 52.55 / 52.55 | 52.35 / 52.35 |
| block | excess | 117/165 | 95 | 51 | 53 | 4964/9426 | 52.66 / 48.07 | 52.73 / 47.88 |

## Interpretation

The rightward shift warned on every quiet control. Its event share must therefore equal the selected groups' share of quiet controls. The 17 recordings accounting for half the excess also supplied 46.06% of the eligible windows. In contrast, the forward response was concentrated even relative to the small share of eligible windows in the six selected recordings.

Selection by event count favors large shares on the original reports. Redrawing the report histories varies report errors, losses and jitter while retaining the same imagery and age estimates. These repeats cannot establish how often the concentrations would recur on new flights. [Omitting one passage at a time](PROJECTION_MIX.md) addresses a different question about the direction and size of the pooled difference. Neither calculation isolates weather or aircraft effects.

## Reproduction

The public calculation reconstructs ranks from frequencies including zero counts. It checks all group totals against the [paired report summaries](metrics/projection_repeats.csv) and uses the selected and remaining counts to recompute the shares.

~~~text
python -B -S -m airwatch.projection_concentration
python -B -S -m unittest airwatch.test_projection_concentration
~~~

The [archive reduction](../airwatch/projection_concentration_study.py) additionally requires NumPy and the three private replay archives. It checks contributing reports across directions, recomputes original warning decisions from both residual components, and reconciles every recording and repeat with the joint outcomes used for the passage analysis. A separate count from the stored decisions checked all 1,029,600 matched windows and all 24 sets of pooled counts. The two public tables contain no recording or passage identifiers.

~~~text
python -B -m airwatch.projection_concentration_study Results/report-projection-v1.sqlite Results/projection-repeats-v1.sqlite Results/projection-mix-v1.sqlite Results/new-counts
~~~
