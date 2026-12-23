# Comparing velocity using the displacement between two optical bearings

The [instantaneous comparison](VELOCITY_SCALE.md) uses a fitted angular derivative and an assumed distance at one report. The alternative here asks whether the reported motion over a connected interval matches the change in optical direction. A longer interval can reduce sensitivity to short-lived angular errors but will also delay a response or dilute a brief change.

## What a single camera measures

Write the two endpoint locations relative to the same camera as R₀u₀ and R₁u₁, with unit sightlines u and positive distances R. Their displacement equals

```text
½ (R₀ + R₁) (u₁ − u₀) + ½ (R₁ − R₀) (u₁ + u₀).
```

Project into the plane perpendicular to u₁ + u₀. The second term vanishes exactly. This works for approaching and receding aircraft even as their distance changes. The first term still contains the **mean of the two endpoint distances**. It offers no direct measurement of the radial component. Curvature inside the interval does not invalidate the identity. The integral of a sampled velocity series can still be inaccurate during rapid maneuvers.

Average the reported ENU velocity with the trapezoidal rule using the actual packet times. Project that average into the same plane and subtract the optical displacement divided by elapsed time. The output is mean reported-minus-optical velocity in m/s along camera right and up at the bisector. Do not interpret it as body heading, absolute altitude rate, or speed at the final instant.

| Distance model | Calculation |
|---|---|
| Ray | Mean reported slant range at both endpoints |
| Span | Mean optical apparent-span distance at both endpoints |
| Span10 and Span20 | Most favorable distance within 10% or 20% of the span mean |
| Segment | Most favorable distance between the two available means |
| Free | Most favorable nonnegative distance |

Only Ray and Span give point residuals at a specified scale. The other methods minimize over their respective intervals. A small residual at the best fitting distance does not establish agreement. A discrepancy parallel to the angular movement can be absorbed into the scale. The optical span can also be wrong at both endpoints. The percent allowances are sensitivity tests with no guaranteed coverage.

## Timing and support

The packet observer uses five, ten and twenty packet intervals at 5 Hz. Every intervening report must have a valid bearing fit and velocity on the same track and epoch. A missing endpoint span removes only the scale choices that require it. A gap above 300 ms, a changed track or a moved origin restarts the history. A centered optical fit requires later imagery. A decision therefore cannot be released until the last bearing is available. Results across adjacent reports overlap.

```powershell
python -m unittest airwatch.test_chord_velocity
```

## Single-stream consumer

```powershell
python -m airwatch.unified_stream --id S04 --events Results/Recognition/weather/AxisExample852/events.jsonl
python -m unittest airwatch.test_unified_stream
```

This accepts the same local arrivals as [track_stream](TRACK_STREAM.md), including stdin. Each report gains a `changes` object from the [change comparison](JOINT_CHANGE.md). Each released velocity fit may include `chords`, with actual endpoint times, interval count, weakest contributing support and a map of residuals. An empty list means there was insufficient contiguous support. Missing scales have no measurement. A position change and a velocity discrepancy can share an erroneous range or association. They are correlated evidence. No combined probability or automatic identification is implied.

In a local CLI check, all previous position, height and velocity fields matched the original consumer for every packet on two 16 s development streams. The S04 example had 474 released frames, 80 reports, one Joint5 start and no velocity packets with measured speed. The DA42 heavy departure from Cadence836 with the speed10 and radial150 perturbations had 480 frames, 80 reports and 73 velocity estimates. It yielded 68, 63 and 53 contiguous comparisons at one, two and four seconds respectively, including 66, 61 and 51 with span. Median processing over three in-memory passes was 551 ms and 645 ms respectively on the development laptop while another replay ran. This excludes parsing, serialization, rendering, inference and waiting for future images. No camera-to-display timing is implied.

## Fixed-time development comparison

Chord880 uses the 24 archived 720p optical histories and 12 clock and noise draws from [Direction855](VELOCITY_SCALE.md). There is one opportunity per combination, fixed at packet index 73 (about 14.64 s), even if the camera has lost the aircraft. The full trailing one, two or four seconds follow the 7 s intervention. No best time or peak is selected. These repeated draws reuse camera data. They cannot establish accuracy on real aircraft.

Test unchanged noisy positions, ±150 m along the instantaneous sightline, a 25 m east shift, a 10 m upward shift and a 200 ms position lag. For the two radial arms the original and reversed signs are relative to the velocity intervention sign, which alternates by draw. Each position is crossed with unchanged velocity, 2 or 5 m/s lateral or vertical changes, 10 m/s along travel or the sightline, and a five-degree course change. The two channels vary independently. Even an instantaneous radial change can have a small nonzero time-averaged projection in a turn.

Rate_ray and Rate_span use the same centered optical fits and corresponding scales to compute the instantaneous [velocity residual](VELOCITY_SCALE.md) at each report. Lift each two-component residual back to east, north and up using its local tangent axes. Average using actual packet times and project onto the common endpoint plane. This comparator needs the scale at **every** packet. It discards each instantaneous radial component and so need not equal the displacement approach on curved tracks.

Only after both methods run, project the trapezoidal mean of the known injected velocity change onto the true endpoint plane. Score right and up errors together as a vector norm. Check reference attribution for every contributing optical fit, including the interior of each chord. Keep unverified, wrong and unsupported comparisons in the study. Compare the fixed 2 m/s threshold to a matched unchanged-velocity control at the same position. This fixed-time screen cannot measure first-alert delay or continuous false alarm exposure.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.chord_campaign "$r/Cadence836" "$r/Chord880" --until $until
python -m unittest airwatch.test_chord_trial
```

### Reading the table

`raw` counts every residual at or above 2 m/s. `flag` requires verified attribution, and `control` counts verified quiet controls. `paired` requires both a flag and its corresponding quiet control. For fixed scales only, `detected_accurate` also requires vector error at most 1 m/s. The profiled methods have no point-error scores. In the Ray and Span rows, `matched` and `reference` give error on identical verified support for the chord and rate estimator respectively. `common` counts pairs of quiet controls, with `both`, `gain` and `loss` counting shared flags, chord-only and derivative-only flags on those controls.

```powershell
python -m airwatch.chord_report "$r/Cadence836" "$r/Chord880" --publish "$r/Chord880Tables"
python -m unittest airwatch.test_chord_report
```

## Measured development results

[Chord880](metrics/chord_880/summary.csv) covers 331,776 comparisons. Each row below starts with 288 opportunities. The velocity changes are in m/s. Entries give paired indications at the 2 m/s threshold, followed by the number of those estimates within 1 m/s of the projected change. A nominal 2 m/s change sits at the decision boundary, so even small errors affect which side it falls on.

| Velocity change | Position change | Ray, 4 s | Span, 4 s |
|---|---|---:|---:|
| 5 lateral | Noise only | 238 / 238 | 227 / 185 |
| 5 vertical | Noise only | 238 / 238 | 227 / 185 |
| 2 lateral | Noise only | 128 / 128 | 114 / 92 |
| 2 vertical | Noise only | 126 / 126 | 172 / 131 |
| 10 along travel | Noise only | 62 / 62 | 85 / 64 |
| 10 along travel | 150 m along the ray, same sign | 0 / 0 | 87 / 66 |
| 10 along travel | 150 m along the ray, opposite sign | 188 / 115 | 83 / 64 |
| 10 radial | Noise only | 0 / 0 | 0 / 0 |

At four seconds with no injected position shift, 238 Ray and 227 Span comparisons had verified attribution. Neither flagged any verified unchanged velocity. For the 5 m/s lateral change, 249 raw Ray flags included 11 without verified attribution. Ignoring attribution would inflate this result.

**Longer intervals reduced error but also changed sensitivity.** With nominal position noise and a 10 m/s along-travel change, Ray median vector error fell from 0.255 to 0.167 to 0.099 m/s over one, two and four seconds. Median true transverse signal fell from 1.93 to 1.91 to 1.86 m/s, and verified support from 251 to 245 to 238. The paired indication count fell from 101 to 79 to 62. At four seconds on identical support, the integrated derivative comparator had slightly lower median error than Ray (0.092 versus 0.099 m/s). The Span chord had a small advantage over its comparator (0.573 versus 0.591 m/s on 224 common fits).

**The assumed distance can hide or amplify the same velocity error.** A radial position shift in the same direction as the along-travel speed change eliminated all four-second Ray indications for that change. Span retained 87. Optimizing across all nonnegative distances erased every 5 m/s lateral indication in the unshifted arm but retained 238 for the 5 m/s vertical change. The two components have different observability in these geometries. Carry both fixed-scale residuals, the range sensitivity and missing-support counts forward. A small best-fit residual alone cannot rule out a velocity problem.

Audit with `python -m airwatch.check_chord`. See [checksums](metrics/chord_880/manifest.json).
