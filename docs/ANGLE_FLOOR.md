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

## Measured controls

**The false episodes concentrated at long range and began on the sustained level branch.** The [Angle887 table](metrics/angle_887/summary.csv) covers 5,356,800 scheduled reports, paired across methods. Each of the eight settings has 37.2 elapsed hours with 3.298 hours at 5 km or more. The latter group accounted for 19 of 21 Joint5 starts under steady combined noise, and all 15 starts under persistent optical noise alone. No jump branch participated at any episode onset. This finding isolates the affected decision path in these simulations. It cannot isolate the causal effect of distance from the flight patterns, speed and geometry that accompany it.

| Combined setting | Joint5 starts | At ≥5 km | Joint5 starts/h | Extra 0.03° starts/h | Extra 0.06° starts/h |
|---|---:|---:|---:|---:|---:|
| Steady | 21 | 19 | 0.565 | 0.242 | 0 |
| Delay | 25 | 21 | 0.672 | 0.296 | 0 |
| Interruption | 28 | 26 | 0.753 | 0.242 | 0 |
| Both | 33 | 29 | 0.887 | 0.269 | 0 |

The 0.03° allowance met the fleet episode goal on every setting but left eight starts at 5 km or more in **each** combined setting. That works out to 2.43 starts per far-range hour. With Joint5 the corresponding rates were 5.76 to 8.79 per hour and 0.206% to 0.252% of eligible far-range samples were active. These settings share random draws. They are correlated repetitions. The 0.06° and 0.09° allowances produced zero starts across the eight settings. This cannot establish a zero false alarm rate, particularly with little far-range exposure. See the [archive manifest](metrics/angle_887/manifest.json).

## Paired cost on development shifts

[Angle888](metrics/angle_888/summary.csv) retained all 1,784,320 comparisons on [680 stations](metrics/angle_888/stations.csv). Pooling the 39 non-control, non-radial cases across eight noise profiles, two delays and both families gives 424,320 repeated comparisons per method. These totals weight the design equally per trial. They do not estimate field probabilities.

| Added angle | Indications lost | Indications delayed | Lost by 2 s | Prompt accurate gains | Prompt accurate losses |
|---|---:|---:|---:|---:|---:|
| 0.03° | 525 | 614 | 73 | 60 | 17 |
| 0.06° | 1,076 | 506 | 179 | 75 | 27 |
| 0.09° | 1,364 | 340 | 250 | 66 | 28 |

Use **0.06° as the next development reference**. It was the smallest tested allowance with no episodes in the long controls, including the far group. It lost 1,055 signed responses and gained 92 relative to Joint5. Removing an early inaccurate indication can allow a later accurate one. With nominal noise and no delay the 25 m lateral condition kept all 247 prompt accurate responses on each of the 320 circuit and 360 maneuver sets. Under rapid 3 m errors it reached only 43 and 45, respectively. Under combined errors it lost eight and seven raw indications at 25 m. The extra allowance cannot fix fast errors or gradual drift. Follow the [different-window development comparison](BLOCK_CONTRAST.md) separately. Any claim of improvement still requires fresh confirmation.

See [checksums and source identifiers](metrics/angle_888/manifest.json).
