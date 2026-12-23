# A lower bound with uncertain report time

In [Sight906](SIGHT_RESULTS.md) the 250 ms uncertainty budget alone cost 22.5 m. That bound would have to allow rapid motion in **every** direction. The new comparison uses measured camera directions during the timing window, requiring neither an earlier report link nor the reported velocity. It delays the decision to wait for camera samples on both sides of the reported time.

## Observable quantity

Write the eye-relative report as R = P(τ) + d + e. P is the real position relative to a fixed camera. The effective report time τ is unknown within 250 ms on either side of the stamp. The quantity d is the additional spatial error at that time and e represents ordinary position error with norm at most E. We seek a lower bound on the **3D magnitude** of d. There is no estimate of depth, unique direction, aircraft identity or cause.

At each exposure j, let bⱼ be the smallest perpendicular distance of R from any measured line after expanding all bearings by 0.12°. Use an acute angle to a line, so even a point behind the eye can be accepted geometrically. If the target was measured within that tolerance at exposure tⱼ, and the displacement between that exposure and τ is no more than V |τ − tⱼ|, then

```
||d|| ≥ bⱼ − E − V |τ − tⱼ|.
```

This follows from the triangle inequality and contraction under orthogonal projection. V is fixed at 90 m/s. No position report enters detection or filters the measured camera directions.

## Development rules

1. **Single** uses the first exposure at or after the report stamp, as in Sight906. Subtract V times the exposure lag plus the full clock allowance. Only that exposure must contain the target.
2. **Nearest** considers the closest nonempty exposure for each possible τ. Split the clock window at midpoints between successive nonempty exposures. For each cell, subtract V times the largest distance from its exposure to either cell endpoint. Use the minimum of the resulting values. For validity we require that the exposure closest to the actual effective time measured the target. At a tie take the earlier exposure.
3. **Trim two** and **Trim five** use all nonempty exposures. At any possible time take the third or sixth largest value of bⱼ − V |τ − tⱼ| respectively. The result is a lower bound before the ordinary noise allowance if no more than two or five exposure assumptions fail. This remains true when the failures differ between reports. Minimize over time on a 10 ms grid including both endpoints. An order statistic of V-Lipschitz functions is V-Lipschitz. Subtract an additional 0.45 m to cover the worst grid gap.

For each method subtract E and floor the result at zero. Use E = 12, 18 and 24 m. All window methods need at least ten nonempty frames in the 500 ms window. Empty frames contribute no constraint. A camera interruption can cause abstention. Delay output until the first frame at or after the end of the timing window, even if the last usable frame was earlier. Report exposure time separately from any transport and processing latency.

## Paired synthetic camera design

Use the 24 existing clips, 12 draws and six noise profiles of [Camera905](GATE_CAMERA.md). No earlier association or position comparison is carried forward. Use report indices 35 through 78 inclusive. There are 44 reports so the final decision can wait for a complete future window in the 16 s recording. The timing window can include earlier unlinked camera frames. Match every single-frame reference against the same 44 reports. A separate synchronous assumption is intentionally excluded here.

Retain the 16 Sight906 interventions. Also evaluate a position 200 ms ahead, shifts of 25 and 50 m vertically, and a 25 m lateral shift with each sign of the 200 ms time error. Use the unshifted measurement clock for the lateral direction. For the timing-only cases the three-dimensional spatial target is zero. A radial-only 150 m shift has spatial magnitude but earns no visual detection credit. Changes start at seven seconds. Interventions are offline and confined to this local simulation.

Require a positive lower bound at three consecutive packets. Preserve the first qualifying triple, including all unsupported responses. Score its lower endpoint on the final packet, with the effective position time, target identity and perturbation supplied only after all decisions. Check visibility and angular tolerance at the required frames, motion limits, clock range and position allowance on each packet. Verify every bound whenever its assumptions hold. Report failed assumptions separately. Also retain fixed-packet measurements at index 55, including cases without an indication. Quantify paired gains and losses relative to Single at the same E. Treat results as repeated development cases. A positive lower bound is conditional on target presence even before an identity can be assigned.

## Reproduction

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddMinutes(30).ToString("o")
python -m unittest airwatch.test_clock_window airwatch.test_window_camera
python -m airwatch.window_camera "$r/Cadence836" "$r/Window908" --until $until
python -m airwatch.window_report "$r" --publish "$r/Window908Tables"
python -m airwatch.check_window
```

Regeneration requires the same stored camera observations and Sight906 receipts. The table verifier uses the archived summaries. When comparing to Sight906 the earlier final packet at index 79 cannot enter any timing-window evaluation. Do not retrospectively replace the first response with a different clock value or method.
