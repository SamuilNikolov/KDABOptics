# Paired data for later statistical analysis

**Version 1 preserves both the estimates and the cases where no estimate was available.** The primary dataset is the KDAB testbed. One online approach is a separate development case. Its clock and camera are uncertain, so no field frame is labeled as an actual navigation discrepancy.

[Conditions and timing methods](metrics/analysis_conditions.csv) · [Motion and recognition](metrics/analysis_states.csv) · [Paired direction changes](metrics/analysis_pairs.csv) · [Single-clip votes](metrics/analysis_field.csv) · [SQLite schema](../airwatch/analysis_store.py)

## What was retained

| Local table | Rows | Unit of observation |
|---|---:|---|
| `takes` | 49 | One simulated recording or registered pair, with camera settings and a detector profile |
| `states` | 6,419 | One of 131 requested optical epochs, including gaps |
| `observations` | 125,440 | One of ten scheduled 1 Hz reports for a take and timing draw, including losses |
| `outcomes` | 614,656 | A decision and interval for one take, draw, method and displacement condition |
| `field_frames` | 1,763 | A source frame with clip-relative time |
| `field_measurements` | 1,092 | A measurement channel on a field frame, covering 886 distinct frames |

The 49 takes contain **11 named view configurations, five aircraft types, five weather or lighting presets and two detector profiles**. These 11 names span nine distinct simulated aircraft and start-time combinations, with two passages repeated at a different second-camera height. The `trajectory` and `paths` fields use the configuration names. The [coverage plan](WEATHER_LAYOUT.md) explains the grouping limits. There are 20 [simultaneous short-pair recordings](LIVE_PAIR.md) and 29 [registered second-view recordings](MOVING_REPLAY.md). They have different layouts and path coverage. The [exporter](../airwatch/analysis_export.py) reconstructs the optical tracks from the stored detections. It replays the matched reports under nominal geometry. The 614,656 decisions are 49 takes × 256 draws × 7 timing methods × 7 interventions. Only **12,544 take–draw pairs** precede the method and intervention repeats.

The field tables hold 629 gear measurements, 14 paint observations and 449 recognition records, kept on their original video timebase. Different channels can refer to the same frame. Blank values remain null. Absence from the selected scoring window differs from a recorded abstention. Do not merge these samples with synthetic truth or use them to infer false-alert rates.

## What the measurements show

Twelve integer-second checks per take, at seconds 3–14, reproduce the [full-pass optical audit](PERSISTENT_GAP.md). Errors below are mean absolute errors on supported optical estimates. The comparisons use the original exposures without a processing deadline.

| Simulated configuration | Positions supplied / scheduled | Along runway | Height | Along speed | Correct type / votes |
|---|---:|---:|---:|---:|---:|
| Simultaneous | 180 / 240 | 5.14 m | 0.25 m | 3.51 m/s | 78 / 104 |
| Registered | 222 / 348 | 3.71 m | 0.35 m | 1.58 m/s | 147 / 166 |

Under backlighting the four simultaneous takes had 12 of 48 optical states at these integer epochs, no type votes and **zero usable 1 Hz comparisons out of 1,024 scheduled**. Both profiles saw the same trajectory definition, but different takes. A table restricted to successful comparisons would hide this failure. All 11 configuration groups remain in the public files, including groups with zero matched decisions.

On the short pair, with the report 40 m ahead from the start, timing measurements on both sides changed 2,037 matched decisions from unsuccessful to correct relative to broad time bounds. There were 222 correct under both, zero losses and three correct under neither. Another 2,858 histories were unavailable. The design assumes simulated time instruments and known camera geometry. It does not establish field performance.

On the one real clip the earlier family reference is A320 family. The four rows below are outputs on the **same 449 scored frames**. The combined vote and displayed label are processing stages, so these are not four independent classifiers. The display can carry evidence from an earlier image.

| Output | Agrees | Disagrees | Withheld | Agreement among issued labels |
|---|---:|---:|---:|---:|
| Gradient | 252 | 197 | 0 | 56.1% |
| Silhouette family | 125 | 88 | 236 | 58.7% |
| Raw combined vote | 109 | 5 | 335 | 95.6% |
| Display label | 237 | 16 | 196 | 93.7% |

The 93 explicit gradient `other` labels count as disagreements. A missing label counts as withheld. The raw vote is selective, with only 114 calls in 449 frames. The display has 16 disagreements and only 237 correct outputs across the full set. On the 213 frames that received a silhouette label, it corrected 16 gradient errors while losing 68 correct gradient calls. All observations describe one known-family aircraft. There is no negative aircraft cohort from which to estimate specificity.

## Keys, units and provenance

- `metadata` records the schema context, runtime versions, signed runway basis, seeds, band, age assumption, methods, intervention grid and hashes of the primary analysis modules. SQLite `user_version` is 1. The table `takes` stores input digests, trajectory, weather, aircraft, original profile name, width, capture mode, optics and selected settings. The original paired recordings lack a verified detector-weight digest. Keep those profile names separate from verified model versions.
- Join by `take_id` within an export. For cross-export identity use the source digest and verify the configuration. A take's integer ID depends on input order. `tick` maps to exposure seconds 1.5 through 14.5 spaced by 0.1 s. Coordinates are east, north and up in meters in the simulator frame. Velocities are m/s. State errors use **optical minus truth**. The horizontal error is a nonnegative distance. The reference velocity uses a centered 100 ms difference. The type column may be null even when the position is supported.
- The `samples` view joins packet, take and state. A packet key is `(take_id, draw, packet)`, with indices starting at zero. The time columns use seconds. `frame_reading_s` measures exposure minus snapshot time. `age_reading_s` is the absolute timing instrument. `change_reading_s` is the separate, biased change instrument. The true age, query time, correlated noise and ground truth are for simulation and scoring only. The unshifted residual uses **report minus optical** along the positive runway axis. The unshifted candidate value may exist even on a dropped packet to permit future matched loss studies. Filter to `status='usable'` before using any delivered measurement. Counts are 66,213 usable, 19,304 dropped, 39,889 without a paired state and 34 below the speed cutoff. Unsupported associations have their own status.
- The `paired` view joins interventions to their take. Match across methods on `(take_id, draw, onset, shift_m)`. Use `none` at 0 m, `step` at ±40 m after the early window and `full` at ±40 or ±120 m throughout. Endpoints are in meters. An unsupported or missing decision has null endpoints. A straddling interval remains unresolved. `usable` includes unresolved. `false_alert` is defined on the zero condition only and `correct_direction` on shifted conditions only. Both treat a missing release as no issued direction. Condition on usability separately. The [change statistic](PERSISTENT_GAP.md) answers a different question from absolute displacement. The seventh policy applies the [clock conflict and zero check](ABSOLUTE_CLOCK.md) under nominal timing.
- `field_sources` records each channel's digest and column units. Join `field_measurements` to `field_frames` on `(clip,frame)`. Read `values_json` with the corresponding unit map. Pixel coordinates belong to their own processing resolution. Do not combine pixel positions from different channels without verifying scaling. The [field analysis](FLIGHT_RESEARCH.md) describes the optical assumptions.

## Statistical use

Report at least three denominators per method, covering all scheduled attempts, usable comparisons, and decisive comparisons. Preserve counts of distinct trajectories, takes and families. The timing draws are reused across takes of the same aircraft. Only 1,280 combinations of waveform seed and draw exist, and some age and frame errors repeat even across aircraft. Treat draws as matched perturbations. Do not compute flight-level confidence intervals with packet counts as sample sizes.

Keep entire trajectory families together when separating training, tuning and evaluation. A method comparison should first match the exact source images, evaluation epochs, weather, camera settings and draw IDs. For exploratory uncertainty estimates, summarize paired differences within each independent collection unit and resample at that level while keeping paired methods together. These development paths and repeated synthetic camera layouts are too sparse and confounded for broad claims. For example, every simultaneous sunset take used the trainer path. The backlight takes used a different path. A detector comparison on unmatched takes can measure acquisition differences as well as model behavior.

The following read-only SQLite query keeps recordings with no usable estimate in the denominator.

```sql
SELECT capture, weather, detector, method,
       count(DISTINCT trajectory) AS paths,
       count(DISTINCT take_id) AS takes,
       count(*) AS scheduled,
       sum(usable) AS usable,
       sum(correct_direction) AS correct,
       round(avg(correct_direction), 4) AS scheduled_rate,
       round(avg(CASE WHEN usable THEN correct_direction END), 4) AS conditional_rate
FROM paired
WHERE onset='full' AND shift_m=40
GROUP BY capture, weather, detector, method
ORDER BY 1, 2, 3, 4
```

## Reproduction and privacy

The [public check](../airwatch/check_analysis.py) verifies grouped margins, paired gains and losses, field label accounting, and consistency with the earlier studies. The database, manifests, individual rows, source recordings and model weights stay local. Regenerating the cohort requires the original 20 plus 29 records described in the [replay instructions](PERSISTENT_GAP.md#reproduction). Create a fresh database under the ignored Results directory. Use a separate fresh prefix for the aggregate CSV files.

```powershell
python -B -m airwatch.check_analysis
python -B -m unittest airwatch.test_analysis_store
$sets = Get-ChildItem Results/LivePairs,Results/MotionRun -Directory | Sort-Object FullName | Select-Object -ExpandProperty FullName
python -B -m airwatch.analysis_export Results/measurements.sqlite @sets
python -B -m airwatch.analysis_report Results/measurements.sqlite --prefix Results/groups
```

An optional `--field` manifest names a local clip alias, an ordered one-dimensional NumPy array of frame times in seconds, and CSV channels stored relative to that manifest. The importer subtracts the first frame time and rejects mismatches over 0.51 ms, missing columns, duplicate keys, nonfinite numbers and unknown frame indices. Declare all data columns apart from the two keys, using `label` for strings. Example for a single channel follows.

```json
{
  "clip": "example",
  "times": "times.npy",
  "channels": {
    "gear": {
      "file": "measurements.csv",
      "frame": "frame",
      "time": "video_s",
      "units": {"left": "px", "right": "px"}
    }
  }
}
```

For a single known-family clip with all four label fields in the `recognition` channel, the [field summary](../airwatch/analysis_field.py) accepts the reference explicitly. The four keys are `gradient_choice`, `silhouette_jet_family`, `raw_family_vote` and `display_family`. Never use the reference as detector input.
