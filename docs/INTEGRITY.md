# Checking visual tracks against position reports

Start with the [single-aircraft displacement study](DISPLACEMENT.md). Use the per-track `displacement.assessment` for the primary research comparison. The original fast angular status is retained for diagnostics and can fire frequently on noisy reports.

Run this downstream of a single calibrated rectilinear detail camera with the normal wingspan estimator and no runway constraint. The visual pipeline must work without access to reports. The earlier [angular comparison](RECOGNITION.md#measurement-model) remains available for reproduction. The new comparison keeps distinct packet votes and can also evaluate a group without assigning blame to one aircraft.

```sh
python -m airwatch.integrity --frames observations.jsonl --reports reports.jsonl
python -m airwatch.run --source 0 --calibration camera.json | python -m airwatch.integrity --report-port 49108
```

Use one JSON object per line or loopback datagram. Feed a normalized receiver export. A raw radio message needs decoding upstream. The live reader buffers up to 250 ms of optical records at regular frame rates and counts rejected datagrams. The final flush uses packets already received. Restart both sides after a clock reset. Keep clocks synchronized independently of a suspected timing fault.

```json
{"id":"sim01","t":455.6,"lon":-81.06,"lat":29.18,"h":-17.2,"ground_speed_mps":41.2,"vertical_speed_mps":1.7}
```

Times increase per ID in the same seconds as optical exposures. Height is WGS84 ellipsoid metres. Do not pass pressure altitude as geometric height. Optional ground speed and climb are in m/s. Optional `model`, `heading_deg`, `pitch_deg`, and `roll_deg` require separate trusted metadata or simulator truth. Leave unavailable fields out. Ground track is different from aircraft heading. The [FAA ADS-B FAQ](https://www.faa.gov/air_traffic/technology/equipadsb/resources/faq) explains the altitude and velocity fields.

### Delayed and out-of-order measurements

Use `python -m airwatch.arrival --hold-ms 250 --report-hz 5` for a mixed JSONL stream on standard input. This is a separate adapter. The existing direct UDP reader still expects increasing timestamps per ID. Each line in the mixed stream contains a receiver time and either a complete normalized report, an optical frame or a timer tick. Here a report arrives after an optical frame with a later measurement time.

```json
{"kind":"frame","arrival_s":455.64,"data":{"t":455.62,"observations":[]}}
{"kind":"report","arrival_s":455.78,"data":{"id":"sim01","t":455.6,"lon":-81.06,"lat":29.18,"h":-17.2}}
{"kind":"tick","arrival_s":455.87}
```

- Use one synchronized clock for both timestamps. Keep `arrival_s` in nondecreasing order. The frame and report fields `data.t` may arrive out of order. A tick closes deadlines up to and including its timestamp. Deliver measurements at that instant before the tick. In a live application send regular ticks even during silence.
- The adapter releases measurements in time order, placing reports ahead of frames at the same timestamp. A measurement must arrive by its own timestamp plus the configured hold. This wait does not enlarge the 65 ms exposure matching tolerance. The ordinary candidate, gap, trust and displacement checks operate on original measurement times. Do not replace the measurement timestamp with the arrival timestamp.
- Inspect `delivery.decision_s` for the input clock time at release. This includes the wait for a tick or the next input but excludes downstream CPU and display latency. `delivery.simulated_flush` marks time advanced at replay EOF. Live producers must maintain ticks to measure actual waiting time. Each frame includes cumulative counts, with the final totals on standard error.
- Future and late measurements are excluded. Exact duplicates do not vote again. Conflicting reports for one ID and time produce a position-unavailable record. Conflicting frames are withheld. The queue defaults to 4,096 pending records and 256 distinct report IDs. Overflow is counted. Invalid JSON or malformed input stops the adapter. Restart the process on a clock reset.

Reproduce a local transport experiment from an existing [single-aircraft example](DISPLACEMENT.md). Write to a new file. The report and frame hashes in the example receipt are checked before adding synthetic arrival times.

```powershell
$example = "Results/Recognition/weather/SingleOffset835"
python -m airwatch.delivery_replay $example --profile bursty --seed 0 --output example-arrivals.jsonl
python -m airwatch.arrival --events example-arrivals.jsonl --hold-ms 250 --report-hz 5
```

The `prompt` profile assumes median report delay of 25 ms. The `bursty` and `slow` profiles assume 115 and 360 ms respectively with occasional additional 250 ms delays. Frame delays have median 18 ms before spikes. These are illustrative scenarios, with no measured network or hardware latency. In one 16 s squall replay of the A320neo, the prompt 250 ms run matched all 474 original frame decisions with the same trusted start interval. With bursty delivery, holding for 65 ms accepted only 9 of 80 reports and yielded no discrepancy alert. Holding for 250 ms accepted 71 reports and produced the first alert 1.26 s after the injected shift. Holding for 500 ms accepted 79 but the first alert arrived after 1.50 s. A longer wait trades responsiveness for coverage. Choose the setting from actual arrival logs and an explicit latency budget.

### Report frequency

The [paired trajectory and optical experiment](REPORT_STEPS.md) tests abrupt position changes, packet loss and timing ambiguity separately at each rate.

For one detail camera, pass `--report-hz 1`, `2`, `5` or `10` according to the nominal **per-aircraft position rate**. The default remains 5. Keep continuous optical frames between reports. Each packet counts at most once for a given linked track. The optional synchronized cohort analysis still requires 5 Hz.

| Rate | Max interval retained by the displacement monitor | Averaging window | Minimum distinct measurements | Position gap |
|---|---:|---:|---:|---:|
| 1 Hz | 1.40 s | 3.4 s | 4 | 1.5 s |
| 2 Hz | 0.70 s | 2 s | 4 | 0.75 s |
| 5 or 10 Hz | 0.45 s | 2 s | 6 | 0.75 s |

The rate setting does not enlarge the 65 ms exposure matching allowance. The monitor requires at least 0.9 s of measurements and two consecutive threshold violations for the time-guarded decision. Sparse streams can spend a substantial fraction of the observation warming up. A 1 Hz feed cannot support the separate 12-observation constant translation fit in a six-second window. When data are missing, inspect the gap and evidence counts before interpreting a lack of warnings.

## Interpretation

- Select `--report-sigma-m 3 --report-correlation 0.9 --clock-bound-s 0.25` to reproduce the default conservative settings. These are assumptions about report error per axis, temporal correlation at 200 ms and maximum timing error. Adjust them only using independent calibration. `mean_right_m` and `mean_up_m` use reported minus optical, relative to the viewing direction. `min_transverse_m` allows the most favorable time shift. `constant_offset` is a separate conditional fit for a fixed ENU translation. Weak fits omit the 3D vector. For compatibility, the older `residual.east_m`, `north_m`, `height_m` and `range_m` have the opposite sign.
- `report_id` is a candidate. By default `attributed_id` stays empty. Only set `--trusted-until T` if independent evidence establishes a clean starting interval through absolute exposure time T. A continued unique match can then populate the attributed ID. A conflict or report gap withholds it for that link. Under a mismatch, retain the historical candidate separately. Type conflict requires four disagreements among five recent updates and cannot force a replacement ID.
- To express an invalid fix explicitly, use `{"id":"sim01","t":455.8,"position_valid":false}`. This suppresses even cached coordinates. `report_health` separates a recent invalid position, a silent source, and an expected ID never seen. A late or incompletely synchronized feed can also leave no aligned packet.
- For controlled synchronized feeds only, provide the entire list of expected IDs with `--cohort S01 S02 S03 S04 S05`. This optional independent check can detect an inconsistent set without assigned identities. A stable visual track needs four coherent updates. At least six violations in seven comparisons, including the current one, are required. The gate is the larger of 0.16° and the angle corresponding to 6 m at report range. A continuous isolated track can retain evidence when an unrelated track drops. An incomplete roster cannot certify agreement. `best_worst_m` is the minimum achievable worst distance to a forward ray. The optional report-only jump check predicts three positions from five earlier ones and can flag abrupt changes above 25 m. Camera range corroboration uses the change in span-based residual only when the optical type and link remain stable.

- Synchronize report and exposure clocks. The checker accepts the latest packet no more than 65 ms before an image. It never reads a future position. Four distinct matches within 0.35° and separated from alternatives on either side by more than 0.08° establish a historical link. Nearby recent reports remain competitors for 300 ms. Sparse or unsynchronized feeds can leave comparisons unavailable.
- A locked ID stays fixed. Three distinct packets exceeding 0.16° produce `angular_mismatch`. Beyond 0.35° the prior link has only historical support. Competing matches suppress individual alarms. A continuing optical track can report a gap after 0.75 s without usable updates, or 1.5 s at 1 Hz. Two seconds without updates or 650 ms without a visual observation retire the link. A new acquisition may be wrong if the initial interval was unreliable.
- `scene_check` examines the currently locked and observed subset. On coherent updates it finds the smallest possible worst bearing residual over every one-to-one assignment to fresh reports. Three successive violations produce `set_mismatch`. If the historical assignment fails but another assignment fits, the result is `identity_conflict`. The latter can arise from a visual ID switch, an incorrect starting association, or swapped reports. An unobserved aircraft cannot be verified. A perfectly coincident pair may be indistinguishable.
- Signed `report_right_m` and `report_up_m` are components of the report perpendicular to the visual ray at the reported position. These quantify a mismatch in the image plane. They cannot recover a displacement along the ray. Position, height, slant range, speed and attitude residuals use optical minus reported values. A 1.5 s optical fit with scatter rejection supplies conditional speed estimates. Three range differences larger than both 150 m and 12% of the visual estimate produce a conditional warning. Treat model, motion and range as diagnostics. Missing measurements never count as agreement.
- All thresholds are experimental. Neither a discrepancy nor a gap identifies its cause. The [FAA interference guide](https://www.faa.gov/about/office_org/headquarters_offices/avs/offices/afx/afs/afs400/afs410/GNSS/GPS_GNSS_Interference_Resource_Guide.pdf) describes overlapping symptoms. Receiver coverage, time alignment, camera calibration, data quality and tracking errors also require investigation. Do not use these results operationally.

## Attribution stress tests

The [initial 7,056 windows](metrics/integrity_830/events.csv) use 24 clips, three onset times and 49 conditions with and without a prior match. With the 25 m sideways error already present, none of 144 windows acquired the correct candidate. The [independent cohort test](metrics/evidence_832/summary.csv) detected a spatial mismatch in all 144 without assigning identity. Exchanging IDs before acquisition produced an incorrect candidate in 72 of 72 windows. Historical swaps produced a conflict in all 72, though both altered aircraft had simultaneously linked tracks at the conflict in only 13 windows. The [synthetic close-pair tests](metrics/close_pairs_831/pairs.csv) supply optical rays directly. At 0.30° separation a swap in the feed and a switch in the visual track IDs both raised identity conflicts in all 12 runs after a trusted history. Position data alone cannot attribute the cause.

To recreate the secondary two-aircraft video, run `python -m airwatch.integrity_demo Results/Recognition/weather/IntegrityInputs Results/Recognition/weather/PairExample`. The video uses frozen optical observations, 5 Hz reports, a shared 15 m shift, an ID swap and one explicitly unavailable position.
