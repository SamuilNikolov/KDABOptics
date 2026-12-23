# Prospective analytical validation of position discrepancies

The main improvement was **how often the first measurement was useful within two seconds**. For a 25 m lateral change under nominal noise, Joint5 reached that endpoint in 244/320 circuit trials and 255/360 new maneuver trials. Peak reached 61/320 and 103/360 respectively. Peak gave more correct directions when accuracy and response time were ignored.

The [decision rule and analysis](INTEGRITY_VALIDATION.md), [station protocol](PASS_878.json) and [separate control protocol](EXPOSURE_879.json) were committed locally before sampling. Pass878 has [680 stations](metrics/pass_878/stations.csv) and 892,160 coupled comparisons across conditions. The first family samples fresh points and measurement noise on five existing circuits. The second samples accelerating, turning paths in 18 range, speed and aspect strata. Nine geometry draws were rejected before measurement for clearance. Both families assume an uninterrupted associated optical bearing. No camera pixels, traffic frequencies, field weather or real reception were measured.

## Prespecified endpoints

Each cell uses every station in its family. A successful 25 m response requires a quiet matched control and prehistory, the correct transverse half-plane, at most 5 m vector error and availability within 2 s of onset. The other two endpoints count any post-onset indication on an unchanged position stream. All four use zero added clock delay. Differences and limits are Joint5 minus Peak in percentage points. For the control endpoints, a negative difference is favorable.

| Family | Endpoint | Peak | Joint5 | Difference | Adjusted interval |
|---|---|---:|---:|---:|---:|
| Circuit, n = 320 | 25 m nominal | 61 | 244 | +57.2 | +36.5 to +77.9 |
| Circuit | 25 m slow | 23 | 236 | +66.6 | +45.9 to +87.3 |
| Circuit | Unchanged slow | 100 | 0 | −31.3 | −52.0 to −10.5 |
| Circuit | Unchanged combined | 46 | 0 | −14.4 | −35.1 to +6.3 |
| Maneuver, n = 360 | 25 m nominal | 103 | 255 | +42.2 | +22.7 to +61.8 |
| Maneuver | 25 m slow | 45 | 249 | +56.7 | +37.1 to +76.2 |
| Maneuver | Unchanged slow | 63 | 0 | −17.5 | −37.0 to +2.0 |
| Maneuver | Unchanged combined | 28 | 0 | −7.8 | −27.3 to +11.8 |

The [paired comparison table](metrics/pass_878/precision.csv) contains all 24 intervals using the frozen 0.05/24 allocation, including both individual proportions for each endpoint. Five differences favored Joint5 under this rule. Three control comparisons remained unresolved. Seeing zero indications in these short candidate controls cannot establish a zero false-response rate. These bounds describe the specified analytical draws and exclude systematic simulator error.

## Costs and failure modes

* Under nominal noise Joint5 got the direction right 258/320 and 277/360 times at 25 m, versus 289 and 323 for Peak. Joint5 was silent 62 and 83 times. Of its signed indications one was late on the circuits, while 13 and 22 timely estimates exceeded 5 m error. Median errors conditional on a signed indication were 2.28 and 2.48 m, at median delays of 1.27 and 1.47 s. Delays are on the exposure clock and omit buffering and computation.
* For nominal lateral changes of 5, 10, 15, 25, 50 and 100 m, the corresponding prompt accurate counts were **0, 13, 127, 244, 286, 287** on the circuits and **0, 7, 80, 255, 323, 323** on the maneuvers. At 50 m the direction alone was correct in 319/320 and 360/360. Large shifts do not guarantee accurate initial magnitudes.
* A 200 ms sampling delay beginning with the 25 m nominal change reduced prompt accurate counts to 183/320 and 139/360. Fast-changing errors at 3 m per axis and correlation 0.4 reduced the zero-delay counts to 42 and 44. These secondary comparisons motivate separate work on timing and noise assumptions.
* A fixed horizontal 100 m change along the initial azimuth produced only 21/320 and 111/360 prompt accurate responses under nominal noise. Even those measure the projected discrepancy. A change of 150 m along the evolving 3D sightline has zero true transverse signal. It earns no detection credit. The largest raw Joint5 rates across the radial tests were 4/320 (combined, 200 ms delay) and 7/360 (slow, 200 ms), both inside the declared 5% limit.
* Peak exceeded that radial limit on both families under slow and combined noise with each delay. It also exceeded it on the circuits with persistent optical error and 200 ms delay. The largest rates were 102/320 and 69/360. These are nuisance responses, not depth estimates.

[All conditions and failure counts](metrics/pass_878/summary.csv) · [Range, speed and aspect groups](metrics/pass_878/subgroups.csv) · [Archive checksums](metrics/pass_878/manifest.json)

Run `python -m airwatch.check_pass` from the project root for a local audit. The source-bound regeneration procedure is in the [original validation plan](INTEGRITY_VALIDATION.md). Any subsequent changes based on these results require a separate fresh evaluation.

## Longer controls with no injected spatial shift

**Joint5 missed the false-episode goal in all four combined-noise settings.** The nominal steady control had zero episode starts in 20.67 simulated hours. The combined steady control had 15 over the same duration, across 11 of 100 circuits. The predeclared goal allows 0.5 starts per hour. This is an important failure even though the active fraction stayed below 0.1% in all 17 settings. The long controls expose failures that short unchanged trials missed.

Each setting reuses the same 100 aircraft and draw pairs across methods. All hours include warm-up and missing frames. The active fraction counts eligible samples only. Delay alternates between zero and 200 ms every 30 s. Interruption masks a second of observations every 20 s. Combined noise includes slowly varying 6 m position error, persistent 0.06° bearing error, 0.03° alignment uncertainty and 40 ms timing jitter.

| Combined noise | Peak starts/h | Joint5 starts/h | Joint5 active | Circuits affected | Longest run at 5 Hz |
|---|---:|---:|---:|---:|---:|
| Steady | 98.71 | 0.726 | 0.0250% | 11 | 27 reports |
| Delay | 99.05 | 0.774 | 0.0283% | 12 | 24 reports |
| Interruption | 81.87 | 0.823 | 0.0248% | 10 | 32 reports |
| Both | 81.82 | 0.823 | 0.0317% | 11 | 32 reports |

All combined Joint5 episodes occurred on A320neo or B739 circuits. At the aircraft level each of these exceeded the episode limit in all four combined settings. B739 also exceeded it under persistent optical noise alone (1.125/h), even though the fleet rate there was 0.387/h. Geometry, range and speed vary together with aircraft. This cannot isolate an aircraft-type effect. Peak exceeded the fleet episode limit for steady optical noise, persistent optical noise and all slow and combined settings. Peak exceeded the active-fraction limit for the same cases except steady optical noise.

Inspect [all settings and aircraft](metrics/exposure_879/summary.csv), [individual circuits](metrics/exposure_879/circuits.csv) and [checksums](metrics/exposure_879/manifest.json). Run `python -m airwatch.check_exposure` to audit all 3,400 method and circuit comparisons. Any response to these findings is development work requiring fresh evaluation.
