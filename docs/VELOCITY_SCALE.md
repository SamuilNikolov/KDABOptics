# When a wrong report can mask a velocity discrepancy

The [combined position and velocity replay](TRANSVERSE_VELOCITY.md) showed that a radial shift can make the estimated velocity look closer to the reported velocity even as the two aircraft states diverge. This follow-up reverses the sign of the position change while preserving the velocity change, underlying camera exposures, timestamp jitter and measurement noise.

## A worked example

The heavy-rain DA42 departure uses the same 480 synthetic exposures and 80 packets in both runs. Seven seconds into the recording the simulation adds 10 m/s to the reported horizontal velocity along the flight direction. In one run the reported position also moves 150 m farther from the camera. In the other it moves 150 m nearer. Only the position field changes between runs.

| Method | Farther, scores ≥2 m/s | Nearer, scores ≥2 m/s |
|---|---:|---:|
| Reported bearing and distance | 0/41 | 36/36 |
| Optical bearing and reported distance | 0/41 | 36/36 |
| Optical bearing and apparent-span distance | 30/38 | 25/33 |
| Midpoint of the two distances | 12/38 | 33/33 |
| Best agreement between the two distances | 0/38 | 25/33 |
| Best agreement at any nonnegative distance | 0/41 | 0/36 |

These counts use all available three-report scores from packet 37, the first vote with three changed inputs. They are overlapping comparisons on one example, without reference attribution in the live CLI. Position also influences association and can change the number of available votes. Conflicting report and span decisions occurred in 30 of 38 common votes for the farther report and eight of 33 for the nearer report. This is why the two sources should remain separately accessible.

## Geometry and assumptions

The camera supplies a measured bearing and angular rate w. Project reported velocity onto the tangent plane of that bearing to get z. At an assumed distance d, the transverse discrepancy vector is z − dw. The two components correspond to camera right and up. Motion along the optical ray is not measured. A 10 m/s change in horizontal speed may have a much smaller transverse component.

* `reported` preserves the original computation, first removing line-of-sight motion using the reported bearing. `ray` instead uses the measured bearing for this projection, while keeping reported distance.
* `span` and `midpoint` use the measured bearing with the apparent-span distance or its average with reported distance.
* `segment` finds the minimum norm of z − dw over the segment between the two distances. This is conservative only if that segment contains the actual distance and the angular rate is correct. The two endpoints may both be biased in the same direction.
* `free` minimizes the norm over every nonnegative distance. With a nonzero rate it can remove the entire component along that angular motion if the signs agree. An unresolved discrepancy under this test does not imply that the speeds agree.

The last two methods fit a separate distance per packet. They report the residual after fitting, with `profiled` set to true. This fitted distance is not a measurement. The streaming score takes the norm of the three-packet mean residual. There is no assertion that all three residuals correspond to a single physically consistent distance history. The two profiled methods receive detection scores only, without full transverse vector accuracy statistics.

## Reproduction

Use new output paths. Omit `--reverse-position` for the farther run and add it for the nearer run with seed zero. Both replays matched the in-memory comparator for every packet. The optional `--compare-scales` flag preserves the original fields and adds four comparisons plus `scale_conflict`. This flag in the output is null until both the original report and span scores are available.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.rate_example "$r/Cadence836" farther.jsonl --clip WX_Heavy_departure_DA42 --case speed10 --position radial150
python -m airwatch.rate_example "$r/Cadence836" nearer.jsonl --clip WX_Heavy_departure_DA42 --case speed10 --position radial150 --reverse-position
python -m airwatch.rate_stream --events farther.jsonl --id A --compare-scales
python -m airwatch.rate_stream --events nearer.jsonl --id A --compare-scales
```

## Matched study

Direction855 includes 24 recorded synthetic clips and 12 paired report draws. Each of five position shifts is evaluated with both the original and reversed sign. The unchanged and delayed position settings have no spatial sign and run once. Velocity settings are nominal, lateral 2 or 5 m/s, vertical 2 m/s and along-travel 10 m/s. Each of six distance methods uses the same one-second optical window and 2 m/s threshold. All unchanged baseline settings reproduce Joint849.

The reference remains downstream. A confirmed response requires verification of the first post-change response and the first response supported entirely by changed packets. A paired hit additionally requires a usable, quiet velocity control at the same position setting. The `report_` columns compare methods to the original report scale. The `same_` columns compare reversed to original signs. Gained and lost counts use the corresponding common quiet controls.

```powershell
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.direction_campaign "$r/Cadence836" "$r/Rates842" "$r/Joint849" "$r/Direction855B" --until $until
python -m airwatch.direction_report "$r/Cadence836" "$r/Rates842" "$r/Joint849" "$r/Direction855B" --publish "$r/Direction855Tables"
```

## What changing the direction revealed

[All 103,680 comparisons](metrics/direction_855/summary.csv) passed `python -m airwatch.check_direction`. The first run stopped at the third job because a different order of timestamp subtraction changed a delay by about 7 femtoseconds. The completed run uses the same absolute onset timestamp and percentile calculation as the reference, with exact checks retained.

The following paired detections each have **288 opportunities**. The 150 m position offset is along the instantaneous sightline. Original and reversed denote the sign of that position offset relative to the signed velocity intervention. The sign alternates by report draw. Reversing position leaves the velocity change and simulated optical exposures unchanged.

| Distance method | 10 m/s along travel, position unchanged | 10 m/s original | 10 m/s reversed | 2 m/s lateral original | 2 m/s lateral reversed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reported | 239 | 14 | 208 | 211 | 87 |
| Measured ray | 235 | 10 | 208 | 212 | 86 |
| Span | 151 | 151 | 151 | 253 | 253 |
| Midpoint | 212 | 102 | 247 | 276 | 206 |
| Segment | 145 | 7 | 154 | 236 | 105 |
| Free distance | 0 | 0 | 0 | 0 | 0 |

For the 10 m/s intervention the reported scale gained 158 and lost zero detections when reversing position among 216 common quiet controls. With the original sign, reported scale had just 222 usable quiet controls, compared with 284 at span scale. A radial position change alone produced 59 confirmed velocity responses using reported scale, four using span and two using midpoint. Apparent speed discrepancies can arise from position error alone.

The measured ray helped when the **direction** of the reported position was wrong. Under a 25 m east shift with a 2 m/s lateral velocity error of the original sign it recovered 287 paired responses against 188 at reported scale, with 99 gains and zero losses on common quiet controls. Reversing that position shift gave both methods 288. Projecting onto the measured ray still inherits errors in reported distance. Span is a useful independent check on that sensitivity, but also lost 88 paired responses relative to the report total for the along-travel change without a position shift. Preserve both outputs and their disagreement flag.
