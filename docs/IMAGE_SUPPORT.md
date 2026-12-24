# Did the camera add evidence?

An alert can survive a camera check simply because both tests reuse the same reported position. To test this, hold all reports and delivery times fixed and change only the delivered bearings. Compare whether a camera-backed decision persists when the image follows the reported shift.

[Per-direction results](metrics/latency936/image16.csv) · [Shared cache estimates](PEER_CLOCK.md) · [Independent timing](WITNESS.md)

## Three replays per comparison

1. A control has the original simulated camera observations and zero imposed displacement.
2. A shifted report moves by ±25 or ±50 m along travel. The camera still sees the original track.
3. The exact same shifted reports are paired with altered camera observations. From the event onward the simulator adds the ideal difference between the displaced and original unit bearings to each observation and renormalizes. This preserves observation times, missing frames, angular noise to first order and track identifiers. No target labels are needed to modify the rays. There is no new rendering or detector pass.

The third replay is a **counterfactual test of the comparator**. An instantaneous bearing change does not model physical aircraft motion or tracking through an image jump. No true positions or event times are passed to the online check. Under hidden latency, age errors still exist even in the third replay. A response there is therefore evidence of sensitivity to timing and noise, not necessarily a false detection.

A correct response requires the first indication to have the right sign, no premature indication, a silent zero-shift control and a retrospectively verified target link for camera methods. A **selective** response also requires no indication on the altered camera replay. Motion-only alerts must be identical on both tapes. Every replay checks that property and the original image gate against the previous implementation. Controls are reused across signs and sizes. There are 16 timing histories per fixed synthetic clip, 24 clips and two directions. These are repeated measures on the same footage.

## Ordinary timing, 25 m

Each row has 768 shifted opportunities and 384 clean controls. All rules were quiet on those controls. The matched column is the number of indications with the image following the shift. Selective counts use paired outcomes, so subtracting matched responses from correct signs will not necessarily reproduce them.

| Rule | Right sign | Matched responses | Selective | Selective within 5 m |
|---|---:|---:|---:|---:|
| Motion only | 622 | 622 | 0 | 0 |
| Post-change level above 2 m | 394 | 146 | 249 | 209 |
| Change in optical residual above 2 m | 378 | 145 | 235 | 198 |
| Both above 2 m | 349 | 92 | 258 | 218 |
| Both with geometry-scaled threshold | 356 | 90 | 267 | 223 |
| Use 200 ms of exposures at each report | 354 | 93 | 262 | 220 |
| Stricter history rule | 309 | 68 | 242 | 201 |

The scaled gate lost 38 correct signs relative to the original level check but reduced matched responses by 56. It gained 14 selective estimates within 5 m. At 50 m, the same comparison improved selective estimates within 5 m from 286 to 368 of 768. Extra exposures did not improve on the simple scaled gate in either size group.

For the scaled test, estimate how much of the proposed displacement is perpendicular to the latest line of sight. Require both the post-change median and its change from the linked pre-event median, projected along travel and oriented by the proposed sign, to exceed half this projected distance with a 1.25 m minimum. The history variant computes report offsets over a nominal 200 ms exposure window using delivered samples only. The strong version uses a 2.5 m minimum, 60% of projected distance and two supporting post-change samples.

## Hidden cache change, 25 m

| Rule | False controls / 384 | Right sign / 768 | Selective / 768 | Selective within 5 m / 768 |
|---|---:|---:|---:|---:|
| Level | 83 | 229 | 126 | 19 |
| Scaled | 76 | 209 | 159 | 20 |
| Strong history | 66 | 200 | 159 | 17 |

Geometry improves the ability to distinguish these camera interventions. It barely improves the hidden-delay distance estimate. Both timing conditions use independent onset, loss and noise histories across seeds, with the same draws across paired conditions. Results are exploratory. Lock the gate before applying it to new timing seeds and camera views.

## Run locally

```sh
python -m airwatch.epoch_demo --clip airbus --case shift --export airbus-shift.jsonl
python -m airwatch.image_support --id DEMO --events airbus-shift.jsonl
python -m airwatch.image_support --benchmark 20
python -m unittest airwatch.test_image_support
```

The first two commands need only the checked-in example and [Airwatch environment](RECOGNITION.md). Inspect the `support` field. Missing methods lack the required evidence. All decisions remain conditional on valid timestamps and linked observations. For the full counterfactual experiment, use `python -m airwatch.image_trials Results/Recognition/weather/Cadence836 image16.csv --first 630000 --count 16` with the local camera cache.

One laptop run of 200 preloaded 16 s replays per approach took 6.39 ms median / 7.00 ms p95 for the original comparator and 7.00 ms / 7.69 ms with all camera checks. The benchmark alternates order and skips the warm-up pass. It excludes rendering, image detection, I/O, networking and the wait for new reports.
