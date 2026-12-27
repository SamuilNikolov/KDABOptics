# Measuring displacement after a camera-supported decision

The [range transfer test](AID_RANGE.md) tracks when optical association and magnitude estimation fail as the imposed displacement increases to 120 m.

**The first distance estimate was often far too large without an independent position clock.** On 241 supported shifts, a joint motion and optical correction reduced mean absolute error from 35.26 to 10.06 m. The paired reduction was 25.20 m (SE 0.94). It raised the count within 5 m from 10 to 69. That is still only 69 of the original 2,400 shifted histories. The correction does nothing for missed shifts, false flags or incorrect direction.

**The same fitting strategy traded small errors for fewer large errors with both aids.** On 1,108 supported histories, mean absolute error fell from 7.39 to 5.80 m (paired reduction 1.60 m, SE 0.23). The 90th percentile fell from 24.14 to 13.16 m. But 33 fewer estimates fell within 5 m. The most useful estimate depends on whether the target is low average error or precision inside a narrow tolerance.

[All point estimates](metrics/pulse/aid_distance.csv) · [Regression parameters](metrics/pulse/aid_distance.json) · [Detection opportunities](MEASUREMENT_AIDS.md) · [Changing displacement](AID_CYCLE.md)

## Same verified decisions, different estimates

The support column stays fixed. The last three columns give conditional mean absolute error. All rows use the original verified motion rule, the nominal 2% calibration and a lower limit above 10 m.

| Inputs | Supported | Original within 5 m | Joint within 5 m | Original | Motion correction | Joint correction |
|---|---:|---:|---:|---:|---:|---:|
| No extra measurements | 241 | 10 | 69 | 35.26 m | 9.71 m | 10.06 m |
| Independent position clock | 885 | 563 | 494 | 6.12 m | 5.96 m | 5.81 m |
| Clock and surveyed bearings | 1,108 | 661 | 628 | 7.39 m | 7.18 m | 5.80 m |
| Both with a clock jump | 873 | 342 | 303 | 9.50 m | 9.00 m | 8.55 m |
| Temporary shift on the transfer panel | 208 | 138 | 106 | 5.80 m | 5.84 m | 5.84 m |
| Reversal on the transfer panel | 401 | 163 | 158 | 7.93 m | 8.31 m | 7.97 m |

A simple midpoint between the estimate and the lower limit reduced the first row to 12.11 m. It increased error to 11.64 m with both aids. The separate learned step screen with both aids showed a different tradeoff. The joint correction reduced mean error from 12.24 to 7.02 m and increased estimates within 5 m from 569 to 594 on 1,243 supported histories.

## Design and limits

Freeze the original lower limits, claims and review times. Extract the first qualifying report per shifted history. Score its point estimate only when the complete history satisfies the [support criteria](MEASUREMENT_AIDS.md#what-the-methods-can-see). Later reports can invalidate the history but cannot improve its estimate. The mean error denominator is the supported count. The paired gain in the within-5 m rate uses all 2,400 shifted histories. Ten timing blocks keep the signs and the ten held clips together.

Fit only on the first 24 development seeds and 14 training clips in the persistent study. For each camera-verified candidate, learn the correction to its absolute step magnitude. Training credit is the verified true amount in the claimed direction, zero for incorrect directions, controls or unverified association. Motion uses 14 fitted-motion terms. Joint uses 39 terms including current ray agreement. Both use standardized regression inputs, Huber weights with a 5 m transition and ridge regularization. The corrected magnitude cannot fall below the already issued lower limit. No label, onset time or future observation enters prediction.

The design is exploratory. Coefficients are fit separately for each measurement configuration. Training shifts range from 10 to 65 m. The test distribution matters because the model can learn to pull estimates toward typical magnitudes. Neither absolute error nor this correction validates the screen itself. In particular the fixed step screen frequently ignores clearance and reversal in the transfer panel.

## Reproduce

Use the local Aids and AidCycle archives. Choose fresh outputs. Omit `--freeze` to reuse the published parameters.

```powershell
$d = 'Results/Recognition/weather/Forward10'
python -m airwatch.aid_distance "$d" "$d/aid_distance.csv" --freeze "$d/aid_distance.json"
python -m unittest airwatch.test_aid_distance
```

The analysis reused the earlier two sets of 32,400 synthetic histories. It did not generate new flight footage.
