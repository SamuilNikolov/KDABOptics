# How much horizontal error would explain the apparent height change?

The [component study](HEIGHT_PROFILE.md) found that a constant offset fit can mistake horizontal drift for a vertical error. Allowing unrestricted horizontal drift made the short records almost useless for height estimation. This experiment instead reports a **sensitivity curve** for a fixed optical track, with no need to infer a unique 3D position.

## Reading the result

The streaming tool reads [local arrival events](DELIVERY.md) with one previously identified target. It uses two-second optical fits centered on the report times, so decisions arrive at least one second later. The report positions are relative to the optical center, in metres east, north and up. Exposure times, report times and the camera calibration must agree.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.delivery_replay "$r/SingleOffset835" --profile prompt --seed 0 --output "$r/elevation-input.jsonl"
python -m airwatch.elevation_stream --events "$r/elevation-input.jsonl" --id S04 --duration 6 --hold-ms 250
```

- `estimate_m` is a weighted mean height residual. Positive values put the report above the projection at the reported horizontal coordinates. The accompanying `mean_time_s` describes where that average lies in time.
- `conditional` contains one interval per horizontal error allowance. A positive or negative sign applies only under that allowance, clock bound and noise model. Zero leaves the direction unresolved. The horizontal allowance is the maximum systematic error at any sample, in addition to modeled random noise. An allowance should come from independent evidence. Choosing one after seeing the desired height result invalidates that interpretation.
- `critical_m` is the horizontal allowance at which the interval first contains zero. This is a sensitivity threshold, not an estimate of the horizontal error. A positive excess on an exactly horizontal sightline has no finite threshold and is represented by null.
- An unavailable fit makes no claim about agreement. A released interval can still be misleading if a camera association is wrong, the height references differ or the timing and uncertainty assumptions fail. A geometric mismatch alone does not identify a radio fault.

## Measurement model

For optical azimuth unit vector **u** in the horizontal plane, elevation **e**, and eye-relative report **p**, calculate

```text
a = (−tan(e) u_east, −tan(e) u_north, 1)
h = a · p
```

The measured ray has zero dot product with **a**. A horizontal error of length at most D changes h by at most D |tan(e)|, even when the error direction changes freely over time. A clipped, normalized least-squares weight vector w is shared across allowances. Every weight is nonnegative and they sum to one. Its design matrix adds two outer-product penalties to the measurement covariance, one for a fixed 50 m horizontal scale and one for the timing bound. Clipping is a heuristic. The design scale shapes the weights and does not constrain the physical error.

The interval half-width combines three terms.

1. Three modeled standard deviations of the weighted residual. The covariance includes 3 m report noise with correlation 0.9 per 200 ms by default, an independent angular term of 0.02° and a common 0.015° angle uncertainty.
2. The maximum first-order change from a shared time shift of up to 250 ms in either direction. The derivative uses the measured angular rate and the reported depth.
3. The allowance D multiplied by the weighted mean of |tan(e)|.

Only the third term changes with D. The horizontal contribution is bounded for the measured rays. The other two terms use estimated depth and a linearization, and can be wrong under rapid motion or biased range. Overlapping optical fits are correlated. The intervals have no guaranteed confidence level. The estimator excludes near-vertical or behind-camera geometry.

## Replay check

The command above reproduced all 80 in-memory records from the A320neo squall example. The shift was +25 m north and +10 m up from 4 to 12 seconds, without additional position noise. Ten overlapping six-second windows were entirely in that interval. The first decision arrived 11.30 s into the clip. The median estimate was +9.88 m and the median critical allowance was 457.37 m.

| Horizontal allowance | Median lower endpoint | Median upper endpoint | Positive signs |
| ---: | ---: | ---: | ---: |
| 25 m | +3.62 m | +16.14 m | 10/10 |
| 50 m | +3.41 m | +16.35 m | 10/10 |
| 200 m | +2.15 m | +17.60 m | 10/10 |
| 500 m | −0.36 m | +20.12 m | 0/10 |

This is one shallow viewing geometry. The table describes repeated measurements of a single simulated event.

## Analytical results

[Elevation856](metrics/elevation_856/summary.csv) contains 54,720 analytical fits, each scored at six allowances. The table uses 3 m report noise, a 30 s interval and 320 stations. The first two columns count correctly signed 10 m height results paired with quiet controls. The last two count false height signs when the erroneous ground coordinates move along the horizontal bearing. The 500 m change left 24 stations outside valid geometry. All other columns had full support.

| Allowance | Height alone | Height with lateral drift | False signs at 150 m ground error | False signs at 500 m ground error |
| ---: | ---: | ---: | ---: | ---: |
| 0 m | 317 | 317 | 126 | 225 |
| 25 m | 303 | 303 | 110 | 220 |
| 50 m | 263 | 263 | 97 | 215 |
| 100 m | 212 | 212 | 54 | 197 |
| 200 m | 176 | 176 | 0 | 172 |
| 500 m | 68 | 68 | 0 | 0 |

At 50 m allowance, height with lateral drift had median absolute error 0.89 m and p95 2.98 m across all stations. Of the 263 paired signs, 225 were within 2 m. The [unrestricted horizontal model](HEIGHT_PROFILE.md) recovered 165 paired signs and 114 within 2 m. With east drift the new method recovered 260 paired signs and 220 within 2 m. Lateral, east and north drift alone each produced zero false signs in these runs.

**This gain depends on the allowance.** The simulated horizontal drift reached at most 30 m from the midpoint position. A 150 m radial ground error exceeded the 50 m allowance and produced 97 false height signs. Combining that same ground error with a 10 m height error of the same sign produced 14 wrong directions among 194 signs. With 200 m allowance the pure ground error produced no false signs, at the cost of substantially fewer detections of a real height change. The critical allowance should accompany every sign. No value here constitutes an operational default.

Verify the analytical archive with `python -m airwatch.check_elevation analytical`.

## Recorded synthetic results

[Elevation857](metrics/elevation_857/summary.csv) contains 10,368 fits on **24 image recordings** with 12 report draws apiece. The following six-second results use a 50 m horizontal allowance. Count every replay in the denominator of 288. Only windows with verified camera support contribute error measurements. A paired success also requires a valid quiet control. The constant column reproduces the [earlier fixed displacement results](HEIGHT_PROFILE.md) for comparison.

| Height change | Valid | Paired constant | Paired elevation | Paired within 2 m | Median absolute error | p95 error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 m | 211 | 144 | 195 | 145 | 1.32 m | 4.06 m |
| 25 m | 205 | 198 | 198 | 143 | 1.32 m | 4.05 m |
| 10 m with delay | 206 | 143 | 194 | 144 | 1.29 m | 4.03 m |
| 10 m with lateral drift | 204 | 90 | 188 | 140 | 1.45 m | 4.12 m |
| 10 m with lateral step | 170 | 117 | 165 | 122 | 1.37 m | 4.04 m |

With lateral drift and no height change, the new method gave zero false signs among 208 verified windows, down from 29 with the constant model. With both changes, 72 replays lacked a complete window and 12 had unknown optical correspondence. Of 208 raw signs, 196 were verified and 188 had a usable quiet control. The paired results broke down as 23/48 in heavy rain, 80/120 in light rain and 85/120 in squall. These groups have different aircraft mixes and share optical frames within each clip.

Pure ground errors of 150 m and 500 m triggered 3/215 and 108/212 false height signs respectively. Widening the allowance to 200 m removed the first three but left 50 false signs at 500 m and reduced paired 10 m height detections from 195 to 156. A 500 m allowance left no false signs in either ground case, with only 44 paired height detections. The shallow sightlines in these recordings do not reproduce the full range of simulated circuit elevations.

Verify the recorded archive with `python -m airwatch.check_elevation recorded`.

## Comparative protocol

Elevation856 reuses the 320 analytical stations of Height851. Elevation857 reuses the 24 recorded synthetic clips and 12 noise draws of RecordedHeight852. Both preserve the earlier durations, clock settings and original changes. The recorded trial verifies links and decision times against the earlier receipts after computing estimates. Only verified links count toward measured performance. An analytical track assumes an uninterrupted sightline.

Four additional changes test violation of a horizontal allowance. Move the reported ground position along the instantaneous horizontal azimuth by 150 m or 500 m, leaving the true vertical position untouched. Repeat 150 m with a signed 10 m vertical change in each relative direction. The offset can amplify or hide a real vertical difference. A paired success requires the correct sign and a quiet valid control under the same purely horizontal change. The older radial150 case moves along the full 3D ray and has no constant height target.

The overall tables count each base fit once per allowance. Changing the allowance creates no new observations. Group breakdowns use the 50 m allowance and 3 m noise. All are development comparisons. Reproduce after completing the two height studies in the same root. Use the local research dependencies, fresh output folders and an appropriate future deadline.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.elevation_campaign analytical "$r" "$r/Elevation856" --until $until
python -m airwatch.elevation_report analytical "$r" "$r/Elevation856" --publish "$r/Elevation856Tables"
python -m airwatch.elevation_campaign recorded "$r" "$r/Elevation857" --until $until
python -m airwatch.elevation_report recorded "$r" "$r/Elevation857" --publish "$r/Elevation857Tables"
```
