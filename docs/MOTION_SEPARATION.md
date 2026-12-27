# Does changing speed help separate position error from stale data?

**Changing speed helped in these idealized side views. A turn at constant speed was much less informative.** With eight 1 Hz opportunities and a 2 m/s² slowdown, the comparison selected the correct explanation on 4,230 of 6,000 matched cases (70.5%). With straight, constant motion the two inputs were identical and the same comparison scored exactly 50%. Neither result establishes that a specific discrepancy was caused by interference.

[Counts by motion, viewing direction and window](metrics/pulse/motion_separation.csv) · [Code](../airwatch/motion_separation.py) · [Constant-speed reference](GEOMETRY_CONTROL.md)

## Conditions and denominators

This is an isolated comparison of two explanations for an already selected observation window. The experiment assumes the correct aircraft is in view, its identity is known, and the window starts after a change. There is no search, trigger selection or camera association failure here. Do not pool these counts with the full 1 Hz replay.

- At the start of motion the speed is 60 m/s, slant range is 1,800 m and height above the camera is 80 m. Test initial transverse fractions of 10% and 100%. Compare constant speed, acceleration or deceleration at 2 m/s², and constant-speed turns of 3°/s and 6°/s.
- Each arm uses the same 3,000 matched random draws. The arms are unchanged reports, reports displaced by 30 m opposite the instantaneous velocity, a position 0.5 s old with current velocity, and position and velocity both 0.5 s old. A turn is simulated on a circular path. Stale positions are evaluated on the path itself.
- Each opportunity has independent 15% loss. Include 85 ms Gaussian time jitter, a shared uniform timing error up to ±55 ms, correlated 3 m position noise, 0.45 m/s velocity noise and normalized horizontal camera rays with 0.02° component noise. The first four opportunities are a prefix of the eight-opportunity window. At least three observations are required.
- Fit the unknown backward distance from 0 to 90 m or unknown age from 0 to 1.5 s. Use 0.75 m and 12.5 ms grid spacing. Both hypotheses minimize the squared projected error against the observed camera ray, with weights based on measured range and transverse velocity. Under the age hypothesis estimate acceleration from reported velocities only. The current-velocity version subtracts the second-order acceleration correction, while the delayed-velocity version adds it.
- Compare the fit against no change. Require a weighted improvement greater than nine, and an additional score gap above the chosen margin to prefer one explanation. These are exploratory decision thresholds. They are not calibrated significance levels. Retain all non-decisions in denominators.

## Side view with current velocity

Each entry counts correct explanations out of 3,000. The shifted and aged arms are balanced. The margin is zero. The final two columns compare eight opportunities with four in percentage points ± one paired standard error across draws.

| Motion | Shift, 4 | Shift, 8 | Age, 4 | Age, 8 | Shift change | Age change |
|---|---:|---:|---:|---:|---:|---:|
| Straight | 1,374 | 1,548 | 1,305 | 1,452 | +5.80 ± 1.01 | +4.90 ± 1.02 |
| Speed increases | 1,570 | 1,967 | 1,458 | 1,936 | +13.23 ± 1.12 | +15.93 ± 1.12 |
| Speed decreases | 1,539 | 2,122 | 1,565 | 2,108 | +19.43 ± 1.10 | +18.10 ± 1.13 |
| Turn 3°/s | 1,380 | 1,572 | 1,300 | 1,444 | +6.40 ± 1.00 | +4.80 ± 1.00 |
| Turn 6°/s | 1,391 | 1,587 | 1,311 | 1,526 | +6.53 ± 1.05 | +7.17 ± 1.05 |

There were 321 insufficient four-sample windows per arm and none with eight opportunities. This alone explains the apparent improvement under constant motion. The two explanations remain indistinguishable in that case. During deceleration, a fixed lag corresponds to a shrinking offset. A fixed 30 m shift does not shrink. That difference grows over a longer window.

On eight-opportunity clean side views with deceleration, 22 of 3,000 were called shifts and 19 were called stale. At a score gap of one the counts fell to three and four, but the rule then abstained on 815 shifted and 989 aged examples. In the 10% transverse view with zero margin and deceleration, 465/3,000 shifts and 330/3,000 age cases were classified correctly. The same speed change was much less useful under poor geometry.

## Reproduction

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(10).ToString('o')
python -B -m airwatch.motion_separation Results/Recognition/weather/screen Results/motion.csv --count 3000 --until $until
python -B -m unittest airwatch.test_motion_separation
```

Use a fresh filename. The first directory supplies only a stop marker. In the CSV, `truth` identifies the simulated arm. The `rule` column states the assumed velocity timing, regardless of the true arm. The `abstain` count includes insufficient windows, weak evidence and ties. On clean inputs, `correct` counts no decision. On the other arms, `correct` counts only the right explanation. The estimated standard errors describe timing and noise variation conditional on these paths, not generalization across airports.
