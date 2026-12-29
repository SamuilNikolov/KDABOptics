# Checking a replacement track against earlier images

**The rainy A320neo approach recovered 47 additional 3D measurements and 91 usable four-report windows.** Checking earlier camera bearings let the tracker accept the same replacement as unconditional switching. The prior velocity check rejected it. The newly recovered positions still averaged 8.04 m of 3D error. They detected only 26 of 91 forward 25 m displacements.

[All 180 conditions](metrics/witness_gate.csv) · [Camera check](../airwatch/witness_gate.py) · [Reproduction code](../airwatch/witness_study.py) · [Why the original association broke](ACQUISITION_GAPS.md)

## Rainy approach with the moving second camera

| Rule | First change | 3D states / 131 | Additional states | Additional 3D error | Usable windows / 288 | False at 0 m | Correct +25 m | Correct −25 m |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original selection | — | 7 | 0 | — | 0 | 0 | 0 | 0 |
| Previous velocity | — | 7 | 0 | — | 0 | 0 | 0 | 0 |
| Unconditional replacement | 6.5 s | 54 | 47 | 8.04 m | 91 | 0 | 26 | 91 |
| Earlier first-camera bearings | 6.5 s | 54 | 47 | 8.04 m | 91 | 0 | 26 | 91 |
| Tighter bearing threshold | 7.0 s | 49 | 42 | 8.51 m | 88 | 6 | 14 | 88 |
| Repeated bearing check | 8.5 s | 34 | 27 | 8.29 m | 44 | 3 | 2 | 44 |

The 47 additional states had a mean absolute height error of 0.98 m and mean absolute ground-speed error of 3.85 m/s. One had at least 20 m of 3D position error. On the matching fixed trim control the bearing rule recovered 47 states with 7.10 m mean position error and 30 of 91 forward displacements. Both views reuse the same flight.

No other passage or sky switched. The sunset approach still lacks sufficient second-camera detections. No original supported state changed and no original usable window was lost. A stricter rule can change which packets remain in a window and introduce false warnings. Zero false warnings without supporting measurements gives no evidence about reliability.

## Procedure

Use the original first-camera identity and two-second stereo proposals with at least 30 compatible pairs. A proposal must be exclusive, respect other track assignments and pass the causal 3D fit. Poll every half second from 6.5 s. Wait for more than 15 slots without a pair before switching.

1. Project each proposed 3D line back onto the first camera over the preceding four seconds. The earlier two seconds precede the stereo data used to fit that proposal.
2. Require at least 30 first-camera detections in each half, at least a one-second span in the earlier half and valid projections throughout. Divide first-camera anchor distance by observed box width. Require the earlier 90th percentile to be at most 0.10, or 0.05 for the tighter variant.
3. Multiply the observed width by the proposed distance. Require a median absolute log ratio of at most 0.08 between earlier values and the median in the fitting interval. The repeat variant requires the same proposed pairing to pass at two polls two seconds apart.
4. Start the new track without rewriting past results. Use [the transferred timing test](PIXEL_CLOCK.md) with the shared correction and no additional age. These are uncapped original stereo fits, distinct from the corrected reference points used in that test.

The thresholds are exploratory and were chosen after inspecting this approach. The camera test shares the first tracker with the original detector. A proportional change of distance and velocity about that camera can leave both checks unchanged. This cohort contains no demonstrated wrong replacement, so it cannot establish that the rule is safer than unconditional replacement. The additional check took a median 0.164 ms and a 95th percentile 0.328 ms over 362 proposals on this run, excluding detection and proposal generation.

## Repeat and inspect

```powershell
python -B -m airwatch.witness_study Results/acquisition.sqlite Results/projective.sqlite Results/fixed/manifest.json Results/rotation/manifest.json Results/pixel-clock.sqlite Results/witness-gate.sqlite Results/witness_gate.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_witness_gate
```

The local v1 tables keep check metrics and time in microseconds, proposal decisions, and per-take measurements. Join by id to the acquisition archive. Decode `state` as (131,6) float64 position and velocity in local east, north and up axes. `used` is a (96,12) uint8 [packet status code](../airwatch/pixel_clock.py), where zero means used. Decode `residual` as (288,4) float64 report minus optical position and ground speed and `unit` as (288,2) mean horizontal direction. The first three policies reproduce the original 3D estimates. A separate check recomputed all 51,840 window decisions and verified prediction support and newly gained errors. The 96 draws resample simulated reports, with five underlying paths and three skies. Live association is unchanged.
