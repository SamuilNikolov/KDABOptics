# Does the 5% limit hold when an observer counts encounters?

**At the frozen common boundary, every repeat met the 5% control target per window on complete encounters. None met it per encounter.** On exactly the same histories, the mean unshifted warning rate was 3.09% per window and 8.25% per encounter. A single warning in any of three windows counted once for the encounter.

[Plan](PROJECTION_COMMON_ENCOUNTER_PLAN.md) · [420 summary rows](metrics/projection_common_encounter.csv) · [Analysis](../airwatch/projection_common_encounter.py) · [Replay](../airwatch/projection_common_encounter_study.py) · [Tests](../airwatch/test_projection_common_encounter.py)

## What is the denominator?

A recording and a twelve-receipt history define one encounter. Each of three disjoint four-receipt windows needs at least two valid comparisons. We retained the original [control and displacement decisions](PROJECTION_COMMON_TRANSFER.md) for all 5,280 encounters per panel. The camera recordings, nine simulated passages and age estimates were fixed. Only the target reports varied between the 64 repeats.

At the common boundary the original panel contained 1,441 empty encounters, 394 with partial coverage and 3,445 complete encounters. Among the partial encounters, 118 had a warning. The complete encounters gave the following distribution.

| Warnings in the three windows | Original count | Mean count in the 64 repeats |
|---|---:|---:|
| 0 | 3,137 | 3,211.33 |
| 1 | 270 | 255.77 |
| 2 | 37 | 30.41 |
| 3 | 1 | 2.63 |

The 347 warned windows in the original complete sample represented 308 encounters. The 39 repeated warnings came from 37 encounters with two warnings and one with three. Thus the original rate was 347/10,335 (3.36%) per window and 308/3,445 (8.94%) per encounter. This calculation uses the observed co-occurrence of warnings without assuming independence.

## Results across repeats with the shared age correction

Each rate is the mean of 64 panel percentages. The first column includes windows in partial encounters. The next two columns use identical complete encounters.

| Frozen rule | All usable windows | Windows in complete encounters | Complete encounters with any warning | Panels meeting 5% on complete windows / encounters |
|---|---:|---:|---:|---:|
| Fixed threshold of five | 6.38% | 4.87% | 12.56% | 40 / 0 |
| Original common boundary | 4.65% | 3.09% | 8.25% | 64 / 0 |
| Threshold from the other eight passages | 4.82% | 3.28% | 8.65% | 64 / 0 |

At the original common boundary, complete coverage averaged 66.29%. The encounter rate ranged from 6.48% to 10.29%. The paired increase over the rate per window averaged 5.16 percentage points (sample standard deviation 0.52). All nine passages contributed in each repeat. Giving each passage equal weight in the mean of the encounter rates raised it to 14.05%.

## What changes for a displaced report?

We required a quiet, complete control and identical report membership in all three windows. With the original common boundary, a 25 m forward displacement introduced a warning in 437 of 3,137 eligible encounters in the original panel. A rightward displacement introduced warnings in all 3,137. Across repeats the respective mean fractions were 14.53% and 100% among eligible encounters, or 8.84% and 60.82% of all scheduled encounters.

Comparisons between rules require the control to be eligible under both. At the original common boundary, an average of 150.67 fewer complete controls warned than at five. On controls quiet under both rules, the higher cutoff removed an average of 179.94 forward responses and added none. The rightward decision never changed on common eligible encounters. Under an additional 100 ms of age, the common boundary lost 102.64 forward responses on average with no gains on common eligible encounters.

The unit of analysis matters for field planning. An encounter here is a replay on one recording. These counts do not determine the rate per independent flight or per hour. The control target is exploratory.

## Reproduction and verification

~~~powershell
python -B -m unittest airwatch.test_projection_common_encounter
python -B -m airwatch.projection_common_encounter_study Results/common-transfer.sqlite Results/projection-repeats.sqlite Results/projection-encounter.sqlite Results/common-encounter.sqlite Results/projection_common_encounter.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains supported and warned counts, eligibility and response for each encounter. Parent links recover masks, conditions, thresholds, exposures and seeds. In the public file the columns for paired changes compare only encounters eligible on both sides, with identical report membership. The common rate difference is in percentage points. The true-panel count excludes the original panel.

A separate check reconstructed all 24,710,400 stored encounter fields from the individual window decisions and verified 2,550 public statistics and criterion counts. Tests reconcile the original encounter table, the 64-repeat event counts at five and the control results on all usable windows.
