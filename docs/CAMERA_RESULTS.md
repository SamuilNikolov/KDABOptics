# What survived the move from bearings to camera recordings?

**A 25 m lateral change yielded 652 timely estimates within 5 m in 1,728 ordinary comparisons (37.7%).** With nominal noise alone the count was 183/288 (63.5%). The [historical comparison](HISTORICAL_PAIR.md) raised those counts to 1,029/1,728 (59.5%) and 286/288 (99.3%). It also produced a wrong-track indication on unchanged traffic. Keep its results separate and provisional.

The [Camera905 protocol](GATE_CAMERA.md) used the gate selected on [analytical development data](RELEASE_GATE.md). The experiment reused 24 simulated camera clips, with 12 report histories and six noise settings per clip. The [archive](metrics/camera_905/summary.csv) reconciles 1,728 job receipts and 114,048 outcomes across 11 interventions, two association methods and three estimators. This is a development comparison on repeated images. Do not interpret 1,728 as a count of independent flights or use the analytical success rates as camera results.

## First indication

An accurate response requires the first indication within two seconds, a verified association, clean prehistory and matched control, correct transverse direction and vector error at most 5 m. Withheld and unmatched outcomes remain in the denominator. Each entry below uses 1,728 opportunities. Timing uses the camera exposure and excludes processing and transport. No motion correction was added to this experiment.

| Report change | Angle60, ordinary | Linked, ordinary | Gate, ordinary | Gate, historical |
|---|---:|---:|---:|---:|
| 10 m lateral | 65 | 63 | 18 | 30 |
| 15 m lateral | 321 | 330 | 157 | 244 |
| 25 m lateral | 507 | 656 | 652 | 1,029 |
| 50 m lateral | 638 | 751 | 765 | 1,175 |
| 10 m up | 121 | 131 | 33 | 47 |
| 25 m north | 504 | 592 | 545 | 801 |
| Mixed space and time | 498 | 575 | 537 | 801 |
| Growing 2 m/s lateral error | 0 | 0 | 0 | 0 |

The selected gate gave up small changes in return for fewer control indications. Linked and the gate had similar 25 m ordinary counts. Of those paired opportunities, the gate gained 11 and lost 15 relative to Linked. At 50 m, it gained 14 and lost none. These are results for abrupt changes. The 2 m/s ramp moves just 4 m in the first two seconds. Use a [separate drift analysis](TRANSVERSE_TREND.md) for longer intervals.

## Controls and attribution

The table counts raw first indications after the nominal onset on each control. No trajectory labels are required to generate an indication.

| Control | Angle60, ordinary | Linked, ordinary | Gate, ordinary | Gate, historical |
|---|---:|---:|---:|---:|
| Unchanged position | 9 | 9 | 2 | 3 |
| Delay only | 8 | 8 | 1 | 2 |
| 150 m along sightline | 16 | 16 | 2 | 3 |

All ordinary gate indications on these controls occurred when the simulated measurement source and scale changed. In each row the historical method also indicated once on the wrong track in the slow-noise profile. The controls reuse the same measurements. A 150 m radial change leaves the true direction unchanged, so silence there cannot demonstrate range accuracy.

The ordinary receiver drops a contested observation. Historical retains a prior lock provisionally through competition. On 25 m lateral shifts it gained 377 accurate results and lost none compared to ordinary. Of the 1,029 historical successes, 380 had competition in the segment and 983 had at least three unique anchors including one within two seconds. **Every accurate 25 m gate result under either method used some provisional support.** A recent anchor cannot prove identity. One raw historical indication on that intervention belonged to the wrong track. Even with no explicit wrong links, 150 ordinary raw responses lacked verified attribution.

## Why 25 m shifts failed

Assign one outcome per comparison in the order shown. A control failure takes precedence over later problems. The method cannot check a matched counterfactual control or simulator identity during live use.

| Outcome | Ordinary | Historical |
|---|---:|---:|
| No usable measurement | 22 | 21 |
| Failed matched control | 2 | 3 |
| No indication after earlier checks | 645 | 279 |
| Unverified association after earlier checks | 150 | 0 |
| Missing vector or wrong direction | 0 | 0 |
| Later than two seconds | 19 | 18 |
| Timely but error over 5 m | 238 | 378 |
| Timely and within 5 m | 652 | 1,029 |

With fast noise, 172 of 288 ordinary trials produced no indication after earlier checks and just five timely estimates missed on precision. With a simultaneous source and scale change, 69 were silent and 123 timely estimates missed on precision. These are different problems. Reducing the release threshold alone cannot repair the latter error.

## Reproduce

Run `python -m airwatch.check_gate_camera` for the standard-library audit of the [manifest](metrics/camera_905/manifest.json), counts, loss categories, paired changes and overlapping prior studies. With local receipts, use the [rebuild procedure](GATE_CAMERA.md).
