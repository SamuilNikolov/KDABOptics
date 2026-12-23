# How far is the reported aircraft from what the camera sees?

**Report the displacement across the sightline first.** At the MicaPlex viewpoint, the same 25 m error can be obvious northward and much harder to see eastward. The direction of travel, viewing angle, time alignment, calibration and position noise all affect detectability. A single bearing cannot establish range. An unexplained residual is evidence of inconsistent measurements. It does not establish malicious activity, a failure mechanism, or which instrument is wrong.

## Reproduce the single-aircraft experiment

Use the existing local simulation recordings, models and pinned visual records in `Results`. The repository contains the source and numerical tables. Recordings and large intermediate files are local. Each output folder must be new.

```powershell
$root = "Results/Recognition/weather"
python -m airwatch.integrity_inputs "$root/IntegrityInputs"
python -m airwatch.offset_case "$root/IntegrityInputs" "$root/AirbusExample" --weather Squall --actor A320neo --phase departure --enu 0 25 10 --start 4 --stop 12 --video
python -m airwatch.check_displacement
```

Skip input preparation when the verified folder already exists. Choose `Light` or `Squall`, `landing` or `departure`, and `A320neo`, `B739`, `C172P`, `DA42` or `DA62`. The three `--enu` numbers add east, north and up metres to the report. The checker never receives these numbers. The video and original timestamps are unchanged. For the custom example, the reporter is exact apart from the specified shift. The `--sigma` option sets assumed uncertainty in the monitor. It does not add random noise to this demonstration.

The simulator provides states for each exposure. The optical tracker has already processed the recording without the reports. For the example, the scorer copies each original simulated position, adds the known translation in local ENU, converts to WGS84, then sends the result through the same comparison used for normalized receiver inputs. In the saved folder, `frames.jsonl` holds image-only observations, `reports.jsonl` contains the changed reports, `checks.jsonl` holds comparison outputs and `score.csv` joins them to truth after inference. `receipt.json` contains the configured trusted interval and file hashes. See [live checking and input format](INTEGRITY.md).

In the A320neo squall example the position shifted 25 m north and 10 m up at 4 seconds. The total displacement was 26.93 m. The first timing-guarded discrepancy appeared at 5.00 s and cleared at 13.00 s after recovery at 12 s. Over the 30 reports from 6 to 12 s, the expected transverse component had a median of 25.82 m and the measured median was 26.09 m. Median error in the **two-component vector** was 0.33 m, p95 0.41 m. This is one clean report stream with a deliberately large shift. It is not an estimate of typical field accuracy.

The 16 s demonstration uses 480 video frames, including held frames, with 474 unique optical observations and 80 simulated reports. The camera bracket updates with the optical tracker, while the report diamond holds until the next packet. The status uses the most recent comparison. The test input panel and expected trace come from the evaluator. Four in-memory Windows CPU repeats took 0.89–0.93 ms p95 per visual update for the downstream layer, excluding image recognition, file decoding, transport, parsing and display. A 2 s temporal window adds evidence-gathering delay even when the CPU finishes quickly.

## Measurement strategy

1. **Establish a track without moving the detector toward the report.** An earlier consistent interval supplies a candidate link. The main measurement study records the first four seconds of clean association against a five-aircraft report inventory, then follows the selected image track without retargeting. The camera never uses feed positions for training, search, range or pose. If the aircraft entered already displaced, attribution may fail.
2. **Measure signed components.** For the measured unit bearing u and optical center c, construct B with perpendicular unit rows pointing right and up. Compute y = B (reported position − c). The vector y is the report's signed distance from the optical ray in the local tangent plane. Its magnitude is a minimum positional disagreement for an exact ray with the report in front. Calibration error and timing uncertainty weaken that interpretation. A 150 m shift along u gives exactly the same bearing. Report height and the camera's vertical tangent component also differ away from the horizon.
3. **Compare five monitors.** The original gate requires three angles over 0.16°. A per-packet check uses three normalized residual magnitudes over 3.5. A short vector average over the last 2 s requires two scores over 4 and at least six samples spanning 0.9 s. The fourth version accounts for time correlation of report errors. The fifth removes the part that a bounded time shift along optical motion could explain before testing the residual. Keep the fast and conservative results separate.
4. **Model uncertainty explicitly.** Use per-axis random report standard deviation in metres and angular tracking noise of 0.02° multiplied by reported range. Treat a 0.015° alignment contribution as shared across the window. For report timestamps i and j, approximate correlation with ρ raised to the absolute time difference divided by 0.2 s. Sum the off-diagonal variance terms without granting extra independence for changing camera basis. These are research assumptions. Scores and acceptance gates are not calibrated field probabilities. The receiver's advertised quality does not independently prove its position.
5. **Account for timing.** Approximate transverse velocity from the change in optical rays over the averaging window at report range. Minimize the mean residual over a time shift bounded to ±250 ms by default. A plausible shift can absorb a real along-motion discrepancy. Keep `timing_ambiguous` in the record. The fitted time shift is a diagnostic, not an independent clock calibration.
6. **Attempt 3D reconstruction only conditionally.** For a constant ENU translation b over six seconds, fit Bᵢ b ≈ yᵢ by generalized least squares with projected report covariance. Reject singular geometries, suppress full vectors for worst-axis modeled standard deviation over 50 m or normalized scatter above 4. A moving offset can violate this model without triggering the scatter check. The live output withholds weak solutions, while the archived evaluation keeps failed estimates for error analysis. Comparing the optical span position against the report is a separate baseline.

### Why these choices

[Dominé et al.](https://arxiv.org/abs/2411.07956) describe aligning aircraft observations and ADS-B records through camera calibration. For an integrity experiment, calibrate on separate surveyed landmarks or earlier trusted data so that a current error cannot be absorbed by calibration. [Research on independent ADS-B and time-difference measurements](https://www.mdpi.com/1424-8220/21/15/4992) motivates testing residuals relative to uncertainty and varying geometry. [Carey and Joerger](https://www.ion.org/publications/abstract.cfm?articleID=20360) investigate accumulating vector evidence for gradual changes. The implementation here uses a finite optical residual window, without fitting those papers' filters. [Bearing-only tracking research](https://onlinelibrary.wiley.com/doi/10.1155/2011/243268) explains the dependence of range estimation on geometry and apparent target size.

The [FAA ADS-B FAQ](https://www.faa.gov/air_traffic/technology/equipadsb/resources/faq) distinguishes geometric and pressure altitude. Compare WGS84 ellipsoid heights in the same vertical datum and use ground speed separately from heading. Model and attitude fields in this study are supplemental simulator metadata. The [FAA GNSS interference guide](https://www.faa.gov/about/office_org/headquarters_offices/avs/offices/afx/afs/afs400/afs410/GNSS/GPS_GNSS_Interference_Resource_Guide.pdf) describes multiple effects on surveillance. Separate source-reported invalid positions from silence and visually inconsistent positions. Independent receiver diagnostics or another sensor are needed to investigate cause.

## Recorded optical benchmark

[Per-window inputs and estimates](metrics/displacement_835/windows.csv) · [Summary across five methods](metrics/displacement_835/summary.csv)

3,840 windows reuse **24 simulated clips**. There are five aircraft types in light weather and squalls, departing and landing, plus four heavy-rain Diamond passes. Each window samples the first exposure at or after a 200 ms tick. The monitor starts after a clean link at 4 s, gets two seconds of lead-in, then sees eight seconds of transformed reports from 6 s. Both signs are tested, with one noise realization per clip shared between cases for pairing. Exact, independent 3 m, independent 6 m and correlated 3 m report noise use the corresponding assumed uncertainty. Noise is per ENU axis. The lag control substitutes the previous sample's position and keeps the current timestamp. The radial shift follows the instantaneous ray, while the east, north and local-height shifts remain fixed. The rightward shift and ramp are defined relative to the changing line of sight.

The aircraft are near runway height at onset, at slant ranges 1.24–3.01 km and ground speeds 21.3–72.0 m/s. Headings cluster near 65°. The images primarily depict near-frontal aircraft. These are development replays of previously scored trajectories. They do not represent thousands of independent flights, arbitrary airborne attitudes or a fresh real-world test. The experiment quantifies displacement after an earlier match. It does not certify a specific aircraft's identity.

### Correlated 3 m report noise with ρ = 0.9

Each cell counts windows with at least one response during the eight seconds. Delays include only detections. A missed window contributes to the denominator. The last column uses the timing guard.

| Injected condition | Angular gate | Single normalized | Rolling, assumes independence | Rolling, correlated | Timing guard | Median delay |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged, 24 | 18 | 0 | 20 | 0 | 0 | — |
| One packet late, 24 | 19 | 0 | 19 | 0 | 0 | — |
| 10 m sideways, 48 | 48 | 40 | 48 | 38 | 28 | 2.80 s |
| 25 m sideways, 48 | 48 | 48 | 48 | 48 | 48 | 1.00 s |
| 25 m east or west, 48 | 48 | 42 | 48 | 39 | 34 | 1.80 s |
| 25 m north or south, 48 | 48 | 48 | 48 | 48 | 48 | 1.20 s |
| 10 m vertical, 48 | 48 | 44 | 48 | 43 | 43 | 2.20 s |
| 150 m along the sightline, 48 | 37 | 0 | 41 | 0 | 0 | — |
| 2 m/s lateral drift, 48 | 48 | 45 | 48 | 43 | 35 | 6.60 s |

Some methods fired even before injection. The CSV includes these counts. In particular, the apparent radial detections in noisy data are consistent with nuisance responses. No optical bearing alarm occurred on the exact radial tests. An abrupt position jump can be detected as a violation of a report's own trajectory. That check does not independently locate the aircraft. See the [separate jump experiment](metrics/evidence_832/summary.csv).

At 25 m sideways the median error of the final averaged transverse vector was 1.18 m with independent 3 m noise and 3.69 m with correlated 3 m noise. Corresponding p95 values were 2.07 and 7.46 m. For a 25 m east/west shift, the full 3D constant-offset fit had a 4.69 m median error on exact reports but 92.25 m on correlated reports, counting raw weak fits. In the latter case all 48 failed the geometry or scatter gate. Wingspan-based 3D subtraction had a 122.03 m median error there. Retain the observable two-component discrepancy when full 3D is weak.

On the [nominal recorded subset](metrics/integrity_830/baseline.csv), 1,798 of 1,920 primary ticks had the correct candidate link. The camera returned 1,758 correct types, 12 incorrect and 28 with no type among those links. On available poses the p95 errors were 196.28 m horizontally, 2.44 m in height, 3.93° heading, 3.12° pitch and 1.10° roll. Of 1,380 usable speed fits, the median absolute ground-speed error was 20.85 m/s. Do not use those speeds to confirm a discrepancy. The heading regressions failed on secondary traffic, with a median error over 166°. Type agreement is supporting evidence only.

## Independent geometry and timing stress

[Ray-space sweep](metrics/geometry_835/geometry.csv) · [Second-station placement study](metrics/stations_835/stations.csv)

The ray study uses 144 new motion and noise realizations, each replayed in nine cases. It supplies a known associated optical ray with synthetic errors. No additional image recognition is performed. Initial horizontal distances are 1, 2.5 and 5 km. Approach angles are 0°, 35° and 90° relative to the inward horizontal direction. Initial heights are randomly chosen from 30 to 450 m above the observer. Speeds range from 32 to 80 m/s with climb between −2 and +4 m/s. Timestamps vary by up to 25 ms around 200 ms spacing. The report noise process uses correlation 0.9 per sample. Optical error is random plus a shared alignment component. Each condition reuses the same motion and noise. The timing guard was developed after observing the earlier delay control, so this is a paired sensitivity comparison.

| Condition | Correlation-adjusted | With ±250 ms timing guard |
|---|---:|---:|
| Unchanged | 0/144 | 0/144 |
| One packet late | 61/144 | 0/144 |
| 25 m sideways | 144/144 | 129/144 |
| 10 m sideways | 108/144 | 36/144 |
| 10 m vertical | 116/144 | 96/144 |
| 150 m along the ray | 0/144 | 0/144 |

**A second surveyed station is the strongest next test for range.** The placement study reuses the first camera's recorded rays and simulates a second bearing with independent error and exact identity. It assumes common visibility. No second images or actual site survey were collected. The same 960 times are reused across 30 configurations. We independently triangulate, then compare against a report with a 150 m radial shift and 3 m correlated noise. With a perpendicular baseline, simultaneous exposures and 250 m spacing, all 960 samples passed and 3D discrepancy error was 5.84 m median, 16.37 m p95. At 500 m, it was 5.08 m median and 10.05 m p95. At 250 m along the initial horizontal sightline only 13 samples passed. A 24 cm baseline produced no solutions. The design assumes a correctly surveyed alignment and paired aircraft. No placement recommendation overrides site permissions or actual visibility.

## Repeat the studies

```powershell
python -m airwatch.displacement_study "$root/IntegrityInputs" "$root/DisplacementRepeat"
python -m airwatch.displacement_validation "$root/GeometryRepeat"
python -m airwatch.station_study "$root/IntegrityInputs" "$root/StationRepeat"
python -m airwatch.integrity_study "$root/IntegrityInputs" "$root/IntegrityRepeat"
python -m airwatch.evidence_study "$root/IntegrityInputs" "$root/EvidenceRepeat"
python -m airwatch.close_pairs "$root/PairRepeat"
```

The earlier [timing-independent sweep](metrics/displacement_834/summary.csv) and [uncorrected sweep](metrics/displacement_833/summary.csv) share the same recordings. They document method changes. The validation command reconciles the current study's raw errors, delays and event totals and checks 16 table fingerprints across ten archives. A hardware run can change timings. Test on independent surveyed footage and separately synchronized receiver captures before using any thresholds beyond research.
