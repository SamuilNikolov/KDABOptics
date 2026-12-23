# Range and false alerts

The [prospective controls](PASS_RESULTS.md) found too many false episodes during combined report and optical errors. They occurred only on the two jet circuits. These longer circuits can put the aircraft farther from the camera. A persistent angular error of 0.06° projects to roughly 1 m at 1 km and 5 m at 5 km. An average over ten adjacent measurements cannot eliminate a common angular bias.

Angle887 is **new development**. It preserves the original [Joint5](JOINT_CHANGE.md) decisions and compares additional persistent angular allowances of 0.03°, 0.06° and 0.09°. For each two-second window, multiply the extra allowance in radians by the mean reported distance. Add its square to the slow covariance before taking the square root and applying the existing 4.75 multiplier. Retain the larger of this radius and the Peak radius. Two consecutive exceedances activate the level branch. The jump branch stays identical, including its own nominal level requirement. This is a sensitivity study. These allowances have no calibrated field coverage.

Run 36 paired noise draws for each of five circuits per setting with independent development seeds. For each episode, distinguish the branch active at its first sample, including simultaneous starts. Split eligible samples and episode onsets into true range below 2.5 km, 2.5 to below 5 km, and at least 5 km during scoring. No truth enters the detector. Count each episode once even when it crosses a range boundary. A larger allowance can split an episode, so only the active samples must be nested. Use elapsed exposure for episode rates and eligible samples for the active fraction.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_angle_floor
python -m airwatch.angle_controls "$r/Angle887" --until $until
```

Control improvements must be weighed against missed or delayed real shifts in separate development comparisons. Any decision based on this study requires fresh validation.

## Paired sensitivity

Angle888 compares the same four methods on 320 development circuit stations and 360 maneuver draws. The task layout follows [Pass878](PASS_RESULTS.md), with a separate development namespace for measurement errors and maneuvers. Circuit station locations reuse the development sampling schedule. Each profile has 41 control and intervention cases and two report delays. Keep the first indication, including failures of sign, accuracy or timing. All intervention arms use identical optical measurements. Every higher threshold must either preserve the first indication, delay it or withhold it. A later first indication may still be more accurate.

```powershell
python -m unittest airwatch.test_angle_sensitivity
python -m airwatch.angle_sensitivity "$r/Angle888" --until $until
```

### Audit and regenerate

The first table splits episode starts into level only, jump only and simultaneous support. Their sum is the episode count. The sensitivity table uses the [same denominators](PASS_RESULTS.md) as the previous analytical comparison. Gains and losses are relative to Joint5. The `later` count requires both methods to give a raw indication and the variant to respond later. `lost_by_2s` counts reference indications by 2 seconds that were later or absent with the variant. Neither raw timing column asserts correct direction.

```powershell
python -m airwatch.angle_report "$r/Angle887" --publish "$r/Angle887Tables"
python -m airwatch.angle_cost "$r/Angle888" --publish "$r/Angle888Tables"
python -m airwatch.check_angle
python -m airwatch.check_angle_cost
```
