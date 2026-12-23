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
