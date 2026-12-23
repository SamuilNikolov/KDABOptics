# Can two optical stations resolve the missing depth?

A report shifting by 150 m exactly along the sightline produced [no raw angular responses in the analytical test](DIRECTIONAL_SENSITIVITY.md). Multiple lenses sharing an optical center still lack parallax. Two cameras observing the **same aircraft** from sufficiently separated locations give another geometric constraint. This is a field-planning calculation. No second camera is installed, no paired imagery has been captured at KDAB and no rooftop separation is assumed available.

## Measurement model

Each station supplies an estimated eye position x, a unit bearing u, an angular allowance α and an additional spatial allowance e. Model the common target point as

```text
p = x + t u + q + z
t ≥ 0       q perpendicular to u       |q| ≤ t tan α       |z| ≤ e
```

Allow for camera-position uncertainty, differences in the point being tracked on the aircraft and motion since exposure. For the last term multiply an independently chosen speed limit by the absolute time difference **plus** the possible timestamp error. A camera measurement at a wingtip and a report tied to an antenna need a nonzero reference-point allowance. A biased attitude calibration needs an adequate angular allowance. Inconsistent altitude datums also invalidate the comparison.

For the second station with eye y, ray v, half angle β and allowance f, let c = u·v and s = |u × v|. Its nonnegative forward depth cannot exceed

```text
M(t) = (x − y)·v + e + f + (c + s tan α)t.
```

For a unit n perpendicular to v, a necessary condition on t is

```text
|n·(x − y + t u)| ≤ e + f + |n × u| t tan α + M(t) tan β.
```

Intersect these linear inequalities along two perpendicular directions and their diagonals with M(t) ≥ 0 and t ≥ 0. Exchange the cameras for the other depth interval. Project both truncated cones onto each world axis and the primary bearing and intersect the corresponding scalar intervals. The results are conservative outer bounds. A nonempty intersection does not guarantee consistent bearings. A component can remain unbounded. These limits have no statistical coverage guarantee if any assumed input tolerance is exceeded.

## Geometry example

Consider an aircraft due north of camera A at the same height and camera B displaced east. Use the true directions as the measured values. Give each camera a 0.02° error allowance and 0.1 m of spatial uncertainty. Give the report 9 m of uncertainty and shift it 150 m farther north. These are idealized design inputs. The table gives the possible **reported minus optical** displacement along A's ray. Negative and positive limits together leave the sign unresolved.

| Range | Separation | Synchronized | B uncertain by 20 ms at up to 70 m/s |
|---:|---:|---:|---:|
| 1 km | 10 m | +44 to +243 m | −106 to +374 m |
| 2 km | 10 m | −230 to +439 m | −556 to +685 m |
| 2 km | 25 m | +6 to +280 m | −113 to +386 m |
| 2 km | 50 m | +75 to +221 m | +18 to +276 m |
| 2 km | 100 m | +109 to +191 m | +80 to +218 m |
| 3 km | 50 m | −3 to +291 m | −91 to +372 m |
| 3 km | 100 m | +71 to +227 m | +28 to +268 m |

At 2 km a 25 m separation barely resolves this sign under ideal synchronization. Adding only 1.4 m of possible motion at the second camera makes the sign unresolved. Separation parallel to the sightline gives substantially less parallax. With 0.5 m of lateral separation the example has no finite far limit at any of the three ranges.

## Local JSONL consumer

Each line gives one previously associated optical pair. The example uses common local east, north and up metres and seconds on the same clock. The report is optional. The speed limit and error allowances must come from outside the disputed report. A stale pair has no estimate. An inconsistent result means the two optical observations violate the assumed geometry before considering the report. A zero sign means unresolved. A nonzero sign gives a conditional discrepancy, without identifying its cause.

```powershell
'{"track":"one","t":20,"observations":[{"camera":"A","t":20,"clock_s":0,"eye_enu":[0,0,0],"ray_enu":[0,1,0],"angle_deg":0.02,"radius_m":0.1},{"camera":"B","t":20,"clock_s":0,"eye_enu":[25,0,0],"ray_enu":[-0.01249902355,0.999921884,0],"angle_deg":0.02,"radius_m":0.1}],"report":{"position_enu":[0,2150,0],"radius_m":9}}' | python -m airwatch.paired_stream --speed-limit-mps 70 --max-age-s 0.05
python -m unittest airwatch.test_paired_bearings airwatch.test_paired_stream
```

The program accepts `--events path.jsonl` as an alternative to stdin. It does not perform identity association, estimate clock alignment or choose its assumptions from the reported position. The spatial estimates are independent of the optional report. The reported coordinates enter only at the final subtraction.

## Layout experiments

Parallax881 uses the 320 existing analytical development locations, with a single known target, one simulated bearing at each end and unobstructed simultaneous visibility. Parallax882 is a **mixed simulation**. Camera A uses saved synthetic optical tracks at frames 150, 300 and 420 of the 24 development clips. The only signal from B is an analytical direction toward the target. Its visibility and identity are assumed. Twelve measurement draws at each of the 72 exposures vary secondary pointing, survey and report noise and the sign of the shift. No real second-camera performance is measured.

Each hypothetical baseline is 0.5, 10, 25, 50, 100 or 200 m, horizontal and parallel or perpendicular to the modeled 07L centerline. Each camera has an independent 0.1 m survey error in a random direction. Each analytical bearing has 0.012° pointing error in a random tangent direction. The mixed A observation retains its actual measured error. The same noise is shared across layouts and profiles at a station. Simulate 3 m per-axis Gaussian report noise with a 9 m comparison allowance. Some draws exceed that radius.

| Profile | Angular allowance per camera | Change |
|---|---:|---|
| Tight, standard, wide | 0.02°, 0.05°, 0.10° | Synchronized |
| Reference2 | 0.05° | Allow an extra 2 m per camera for differences in the tracked point |
| Guard20, Ignore20 | 0.05° | B observes 20 ms later. Allow 2 m of movement or ignore it |
| Yaw shared, yaw split | 0.05° | Unmodeled ±0.10° lateral pointing shift at both stations in the same or opposite directions |
| Pitch bias | 0.05° | Unmodeled ±0.10° vertical shift at both stations |

The optical rule accepts exactly one A candidate with nonempty bounds against B. Ambiguous pairs abstain. A comparator chooses the widest A observation before testing consistency. In the analytical study these have identical support. Neither rule uses a report. The mixed study matters because a preliminary inspection found 27 of the 72 A exposures had multiple candidates. A large silhouette alone can belong to a neighboring track. The reference identity enters the audit after pairing and report comparison.

For each unchanged report add separate ±25, 50 and 150 m changes along the **true** A sightline, ±10 or 25 m vertical changes, ±25 m north and ±25 m east. Test only the relevant component of each change. Forward differences are projected onto A's measured sightline. The sign alternates by seed. All comparisons reuse the same camera evidence, even on the largest shift. This design isolates spatial sensitivity at a single exposure. It does not measure continuous tracking or time to alert.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.parallax_campaign analytical "$r/Cadence836" "$r/Parallax881" --until $until
python -m airwatch.parallax_campaign mixed "$r/Cadence836" "$r/Parallax882" --until $until
python -m unittest airwatch.test_parallax_trial
```

### How to read the layout results

Each row retains all stations, even when no compatible optical pair is available. `raw` counts nonzero signs, including `wrong_raw` on incorrect **or unverified** links. The other sign and interval measures require verified links. `false_any` counts unchanged reports where **any** of the four tested projections excludes zero. `false_component` restricts this to the tested axis. A matched control needs zero included on all four axes. `signed` requires a matched control and the correct direction of the discrepancy. `reverse` includes any reversed signs on verified links even if the control already failed.

For each reported component, measure open-ended intervals separately from finite widths. Midpoint errors are conditional on finite limits. Since the report shift translates both endpoints by the same amount, that error equals the absolute midpoint of the corresponding unchanged interval. Count signed detections with width at most 50 m and with midpoint errors at most 25 and 5 m respectively. A finite interval can still be too broad to be useful. A small midpoint error in a broad interval can be accidental.

Standard-profile unique results also split by aircraft, phase and, for analytical data, range and aspect. Range boundaries are 1 and 2.5 km. Horizontal aspect boundaries are 45° and 135° from head-on. Mixed results split by recorded weather and frame. The simulation does not model line of sight around buildings or the availability of a camera site.

```powershell
python -m airwatch.parallax_report analytical "$r/Cadence836" "$r/Parallax881" --publish "$r/Parallax881Tables"
python -m airwatch.parallax_report mixed "$r/Cadence836" "$r/Parallax882" --publish "$r/Parallax882Tables"
python -m unittest airwatch.test_parallax_report
```

## Layout findings

[Parallax881 analytical results](metrics/parallax_881/summary.csv) and [Parallax882 mixed results](metrics/parallax_882/summary.csv) contain 483,840 and 1,306,368 comparisons respectively. They share many inputs. The denominators below are 320 analytical locations and 864 mixed draws at 72 synthetic exposures. Each entry requires a verified optical pair, a quiet control and correct sign on a 150 m shift along A's sightline using the standard allowance. The mixed results assume perfect availability of a simulated second bearing.

| Baseline | Analytical across | Analytical along | Mixed across | Mixed across, interval ≤50 m wide |
|---|---:|---:|---:|---:|
| 0.5 m | 0 | 0 | 0 | 0 |
| 10 m | 32 | 20 | 5 | 0 |
| 25 m | 98 | 37 | 440 | 0 |
| 50 m | 156 | 63 | 590 | 0 |
| 100 m | 200 | 98 | 721 | 0 |
| 200 m | 250 | 141 | 755 | 311 |

**Separation matters more than the number of lenses at one location.** At 100 m across, the analytical 150 m shift was resolved at 52/52 near, 142/146 middle and only 6/122 far locations. Median finite interval widths were 40, 104 and 690 m respectively. Only 35 of 320 cases combined a signed response with a width of 50 m or less. On the mixed set the median width was 84 m. Its much higher signed count does not imply tight depth estimates or better calibration. The sets cover different geometry.

At that layout, 25 and 50 m forward changes were resolved in 37 and 112 analytical cases, versus 28 and 495 mixed cases. Vertical shifts of 10 and 25 m were resolved in 70 and 262 analytical cases, versus 284 and 755 mixed cases. These are geometric vertical changes with a common reference, not barometric altitude comparisons.

**Pairing and calibration can dominate the result.** For the 150 m mixed test, requiring a unique compatible pair withheld 108 ambiguous cases and produced no raw indications on unverified or wrong pairs. Selecting the widest candidate instead yielded 36 such indications and 610 signed responses. The standard unique rule had one unchanged report excluding zero on any axis. Narrowing the angular allowance to 0.02° increased signed responses to 785 and unchanged exclusions to eight. With opposed 0.10° yaw errors and the standard allowance, 747 unchanged reports excluded zero, leaving just nine signed responses. With a guarded 20 ms offset the signed count was 638. Allowing an additional 2 m per camera for different tracked reference points reduced it to 542.

For a field pilot, compare physically separated placements with common visibility and independently measured survey, angular and clock errors. A single rooftop rig can still offer coverage. These results give no basis for claiming that adjacent lenses can reliably measure depth at runway distances. The simulated 100 and 200 m cross-runway orientations are design cases, with no actual camera sites surveyed.

Run `python -m airwatch.check_parallax` to check both archives.
