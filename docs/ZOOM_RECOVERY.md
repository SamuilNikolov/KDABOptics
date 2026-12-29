# Recovering stereo measurements during a zoom

The [off-center challenge](SCALE_CHALLENGE.md) shows where this assumption fails and compares a four-parameter fit on different camera views.

**A scale estimate from the background recovered 504 of 600 positions during the 1.25× zoom hold, matching the exact metadata count.** The previous image registration supplied one. Guarding a new second-camera track brought the number of usable 1 Hz histories to 2,878 of 3,840, compared with 2,888 without zoom. This is an offline result on five simulated passages in three skies. It assumes the camera rotates neither during nor between exposures and that magnification changes about the known principal point.

[Positions](metrics/refresh_positions.csv) · [1 Hz evidence](metrics/refresh_radio.csv) · [Scale and service time](metrics/refresh_scale.csv) · [Overlapping tracker windows](metrics/refresh_windows.csv) · [Type releases](metrics/scale_votes.csv)

## Recovering scale from the background

The [estimator](../airwatch/center_scale.py) sees a calibrated reference and one new grayscale image. It takes a high-contrast patch from each usable cell in an 8 by 6 grid. Patches near the principal point or with too little texture carry little information. Search 0.85 to 1.335× in steps of 0.005 and refine around the strongest alignment in steps of 0.0002. Require support from at least six cells and at least 40% of the selected cells. Each frame is measured independently. Neither aircraft position, injected scale, zoom timing nor ADS-B enters the search.

This method was designed after inspecting the KD-431 backgrounds and their failures. It also runs on every exposure, whereas general registration updated every third exposure. It cannot separate camera rotation, a drifting crop center, changing distortion or actual optical focus changes. The test changes the pixels with digital resampling. Reusing the same recordings permits an engineering comparison without establishing generalization.

| Method | Positions / 1,965 | Hold / 600 | After / 240 | 1 Hz usable / 3,840 | Displacement MAE |
|---|---:|---:|---:|---:|---:|
| Unzoomed control | 1,600 | 519 | 197 | 2,888 | 3.756 m |
| Exact scale | 1,537 | 504 | 181 | 2,648 | 3.825 m |
| General image registration | 358 | 1 | 0 | 0 | — |
| Centered scale | 1,539 | 504 | 181 | 2,660 | 3.830 m |
| Centered scale with guarded replacement | 1,585 | 504 | 197 | 2,878 | 3.790 m |

On the **same 1,537 positions** centered scale and exact metadata gave 3.401 versus 3.392 m mean absolute along-track error, 0.306 versus 0.306 m absolute height error and 1.394 versus 1.391 m/s absolute projected speed error. On their 2,648 common histories the discrepancy errors were 3.826 versus 3.825 m. Additional coverage accounts for much of the change in the table.

All 218 additional histories from guarded replacement came from a single sunset C172P track. With the centered estimate and guard, 1,572 negative and 2,725 positive 25 m injections passed the 20 m directional threshold among 2,878 usable histories. Zero-shift controls yielded 51 unresolved decisions and no directional alerts. This imbalance warrants further work. Repeated randomized timings on fixed imagery cannot validate operational false alarm rates.

There were 7,169 available images and 31 missing. The estimator returned a scale on all available inputs. The 95th percentile absolute scale-factor error was 0.000218. Median and 95th percentile registration times were 1.67 and 2.55 ms. The second camera's combined registration and detection took 14.85 and 21.85 ms, with three frames over 33.33 ms. This excludes the first camera, decoding, artificial zoom, rendering and stereo processing.

The width veto below retained 1,064 correct labels and reduced errors from 68 to 25 under the centered estimate. It did not restore a correct fused B739 vote on the sunset crossing.

## What the second eye lost

The [first experiment](DIGITAL_ZOOM.md) detected no supported positions after returning to 1× with general image registration. Inspect the last 60 nominal slots immediately before the final estimate at 14.5 s. In 899 recorded stereo frames out of 900, the original A track was visible 899 times. Both images had at least one detection 841 times. The original B track ID appeared **zero times**. Eight of the 15 windows had an exclusive match to another B ID, seven with a usable motion fit. In the 60 slots before 8 s, only 20 of 900 had simultaneous detections. Replacing a lost ID can help after the zoom. It cannot compensate for missing detections throughout the hold.

## Two ways to recover

Freeze the original A designation. The [shadow policies](../airwatch/second_lock.py) begin at 6.5 s and check each half second through 14.5 s. Use the previous 60 slots only. Require at least 30 geometrically compatible matches and at least 3:2 support against every competing claim on either eye. Exclude B tracks already assigned to another initial pair. Fit the new pair over its own two seconds of history, with no backfill.

* **Replace** permits a new B ID after more than 15 slots without a match for the current pair.
* **Guard** also checks the last fitted velocity. For a gap of t seconds, at most 10 s, require horizontal prediction error at most 15 + 4t m, vertical error at most 5 + t m and vector velocity change at most 10 m/s. These exploratory limits assume nearly steady motion. They are not confidence bounds.

| Registration | Rule | Supported / 1,965 | Added | Added with ≥20 m error | Usable 1 Hz / 3,840 |
|---|---|---:|---:|---:|---:|
| Exact metadata | Original | 1,537 | — | — | 2,648 |
| Exact metadata | Replace | 1,630 | 93 | 0 | 2,866 |
| Exact metadata | Guard | 1,583 | 46 | 0 | 2,866 |
| General image | Original | 358 | — | — | 0 |
| General image | Replace | 485 | 127 | 0 | 72 |
| General image | Guard | 374 | 16 | 0 | 0 |
| Stale focal | Original | 207 | — | — | 0 |
| Stale focal | Replace | 620 | 413 | 94 | 0 |
| Stale focal | Guard | 464 | 257 | 0 | 0 |

The 20 m column concerns instantaneous **absolute along-runway position error**. It is separate from the final discrepancy decision. With the stale lens, unguarded replacement pushed the 95th percentile along-runway error to 43.65 m and projected speed error to 39.58 m/s. The motion guard limited these to 15.38 m and 5.93 m/s. None of the stale-lens methods supplied adequate early and late evidence for a 1 Hz comparison. Under general registration, guard discarded all 72 histories obtained by replacement alone. These mixed results do not justify automatic switching in the tower.

## Why the jet became a twin

On the sunset B739 pass, A alone produced 26 A320neo votes and no correct labels on 124 supported checks, with or without zoom. With the original crop B alone cast 88 B739 votes, one in conflict with A. After resampling and rectifying with exact metadata, B gave 49 DA62 votes and no B739 votes. Thus the original fused result of 87 correct and 25 wrong became zero correct and 75 wrong. The longest uninterrupted run of identical wrong fused labels rose from 11 to 17 checks. These are repeated measurements of one track. Replaying the detector does not isolate a particular internal classifier stage.

The existing [width veto](../airwatch/pair_labels.py) estimates apparent transverse size from the two anchor rays, stereo midpoint and observed box widths. Reject a vote when even the smaller estimate exceeds 125% of the proposed type's nominal span. On those 49 DA62 votes the smaller width was 35.03 to 39.99 m, well beyond the 18.25 m cutoff. The rule withheld all 49. It could not distinguish the A320neo from a B739, which share the same nominal span in this model.

Across all 15 recordings under exact metadata, the upper veto kept 1,073 correct and reduced wrong releases from 76 to 26. A stricter size rule kept 939 correct with the same 26 errors. Requiring both eyes to agree left 852 correct and no wrong releases, at the cost of withholding all 124 votes on this jet pass. These rules never assign a replacement label. Width is affected by aspect, segmentation, partial visibility and stereo calibration. The veto assumes a compatible paired view.

## Local reproduction and statistical use

```powershell
python -B -m airwatch.scale_replay Results/zoom.sqlite Results/fixed Results/Original/pair Results/NewWeather/pair Results/center --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.refresh_audit Results/zoom.sqlite Results/fixed Results/zoom Results/center Results/refresh.sqlite
python -B -m airwatch.refresh_summary Results/refresh.sqlite Results/summary
python -B -m airwatch.scale_votes Results/refresh.sqlite Results/fixed Results/votes.sqlite Results/summary/scale_votes.csv
python -B -m unittest airwatch.test_center_scale airwatch.test_second_lock airwatch.test_refresh
```

Start with the verified KD-431 archive and fresh outputs. For a staged replay add `--archived-only` to the audit, then repeat with a new output and `--extend` pointing to that first archive. The audit verifies source digests, code, reference detections, original estimates and 1 Hz controls. Preserve the local detector manifests, archived traces and version 1 SQLite stores together.

Join by source digest, method and tick for optical states or draw for radio histories. The `methods` table maps each method to registration and lock rule. Camera inputs, initial matches and candidate windows belong to the registration. Decisions belong to each replacement rule. The `emitted` view preserves the original interval even on a failed post hoc identity audit. The votes store keeps labels from each eye, widths in pixels and metres, each decision, trace digest, seed, conditions and missing outcomes. No timing draw counts as a new flight.

For original locks the paired reference is exact metadata. Replacement rows compare to the same registration's original lock. Error columns use absolute values and percentiles use nearest ranks. Positions require optical support. Radio yields count all eligible histories, with any outside support flagged separately. Blanks indicate no denominator. Poll windows overlap. Sky and overall rows reuse the same data. The two-camera run is an offline experiment, with no change to production defaults.
