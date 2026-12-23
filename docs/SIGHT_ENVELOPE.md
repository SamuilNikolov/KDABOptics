# What can be said before a visual match exists?

A [cold start](LINK_AGE.md) produced zero verified post-change measurements in 288 synthetic 25 m lateral trials. A receiver that requires a match before it checks position can remain silent precisely when the report and the image disagree. The new measurement asks a narrower question. **If the target is present among the measured directions, how small could its transverse discrepancy be?**

This is a consistency check for one report against all measured bearings. It does not name a track. It needs neither a prior link nor a complete, synchronized roster of other reports. Without independent evidence that the target is present, a positive result could simply mean that the aircraft is outside the field of view, occluded or missed. A missing detection is not itself an indication.

## Conditional interval

For each bearing and the reported vector R from the camera, form the acute angle to its line. Write the angle as a value θ between 0 and 90 degrees. A bearing error at most ε changes this angle by at most ε. The length of the reported vector projected onto the plane normal to the true sightline is therefore between

```
|R| sin(max(0, θ − ε))    and    |R| sin(min(90°, θ + ε)).
```

Subtract a position tolerance E plus a motion tolerance V times the sum of the observed exposure lag and the assumed clock bound from the lower endpoint, flooring at zero. Add the same amount to the upper endpoint. Projection cannot increase the norm of the position or motion errors. Take the smallest lower endpoint and largest upper endpoint across all directions, with no reported-position gating or assignment. This hull can span several incompatible directions. Even a report behind the eye can yield a zero transverse residual. Do not infer depth from it.

The resulting interval applies to the magnitude of the injected displacement projected perpendicular to the **true exposure-time sightline**. It is deterministic only if the target is measured, its angular error is bounded, the camera position and report share the same coordinates, and both the noise and motion allowances hold. The clock tolerance is acted on through the allowed displacement. Reported aircraft speed is not an input. A positive lower endpoint also bounds the full spatial magnitude from below. No upper bound on the full magnitude follows.

## Development comparison

Use the existing synthetic images starting seven seconds into each recording. Discard earlier associations and initialize the test empty. No target ID or earlier frame is needed. Use the first exposure after each report within 65 ms. Hold the camera fixed. Use all available optical detections, including unrelated ones. Compare the following four assumptions, with V = 90 m/s and ε = 0.12° throughout.

| Label | Position tolerance | Additional clock allowance |
|---|---:|---:|
| Synchronized | 12 m | 0 |
| Clock | 12 m | 250 ms |
| Wide | 24 m | 250 ms |
| Wide synchronized | 24 m | 0 |

The tolerances are stress assumptions. Gaussian errors are unbounded. A quiet run cannot establish calibration. Require a strictly positive lower endpoint on three consecutive measured packets, resetting on a missing observation or gap. Score the first qualifying triple without replacing it. The reported interval is for the last packet of the triple. Use the same rule on unchanged, delay and radial-only controls. Score a positive as supported only if the target really was observed within tolerance and the noise and motion allowances held at all three instants. A timing-only arm can violate the motion bound. Record failures in place.

Include all 24 clips, 12 report draws, the nominal, quick, middle 6 m, slow 6 m, doubling and independent 3 to 6 m replacement profiles of Camera905. Use unilateral lateral changes from 5 through 500 m with alternating sign, shifts along geographic axes, mixed north and delay, radial-only change, drift and the two zero-spatial controls. Evaluate a fixed report near four seconds after onset independently of first indication. Record its lower and upper endpoints, target inclusion and assumption failures, even on silent cases. A single frame or three consecutive observations are correlated, and repeated report draws share images. These are development measurements only.

## Packet replay

```sh
python -m unittest airwatch.test_sight_envelope
python -m airwatch.receiver --envelope synchronized --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m airwatch.receiver --envelope wide --id A --events docs/examples/synthetic_tracks/heavy.jsonl
```

The optional `reports[].envelope` compares each measured report with all directions at the receiving exposure. A missing position, expired exposure or empty direction set makes this measurement unavailable. A gap or change of camera center resets the counter. The `positive_triple` field is an ongoing condition, not a count of incident starts. It remains conditional on target visibility and must never be interpreted as a track ID.

The portable synthetic squall replay gave a first positive synchronized triple with an interval of 8.91 to 43.48 m at report time 937.604 s. The radial heavy-rain replay stayed silent under the same assumption. Both combined CLI runs retained the ordinary output after removing optional diagnostics. The portable examples are demonstrations, not a calibration dataset.

## Sight906 procedure

The camera data contain 45 report opportunities after the cold start. Use zero-based index 20 for the fixed exposure statistic. Match exposure clocks strictly and fail a trial if any report has no timely camera frame. Empty frames are still allowed and break the three-packet run. The synthetic audit computes the actual displacement between the base position used by the report and the camera exposure position. This checks the assumed motion allowance directly. It does not establish that the actual clock error lies within the stated allowance.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddMinutes(15).ToString("o")
python -m unittest airwatch.test_sight_envelope airwatch.test_sight_trial
python -m airwatch.sight_trial "$r/Cadence836" "$r/Sight906" --until $until
python -m airwatch.sight_report "$r/Cadence836" "$r/Sight906" --publish "$r/Sight906Tables"
python -m airwatch.check_sight
```

The 16 cases include unchanged position, delay only, 25 m east, 25 m north, 10 m up, mixed delay with north, 150 m radial, 2 m/s lateral drift, and eight lateral step sizes. An upper endpoint that spans unrelated detections can be much larger than the actual shift. These bounds cannot replace a reliable link.
