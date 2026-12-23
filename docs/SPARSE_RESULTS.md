# Measuring a 1 Hz displacement when the report may be stale

The [receiver timing follow-up](EPOCH_RESULTS.md) tests signed jitter, cache changes, sustained velocity errors and delay drift. It includes portable A320neo and DA62 examples.

**For the first rooftop session, prioritize a trustworthy position measurement time.** Save the original position timestamp and its precision, snapshot generation time, receiver arrival and camera exposure on a common clock. Also log the timing and provenance of velocity. Preserve every duplicate and gap in the raw capture. Measure a clean traffic baseline before setting age bounds. An API poll or last-contact time can describe another field entirely.

![Delayed position comparisons with first and updated displacement estimates](metrics/sparse_928.png)

## Try the ambiguity demo

Run from the repository root with the [Airwatch environment](RECOGNITION.md). No Unreal session, remote connection, antenna, weights or cached recordings are needed.

```sh
python -m airwatch.sparse_demo
python -m airwatch.sparse_demo --case timed_shift --export demo_1hz.jsonl
python -m airwatch.sparse_boundary --id DEMO --events demo_1hz.jsonl
```

Use an unused export filename. This straight crossing moves at 50 m/s. One version gets 0.5 s older at second five. In the other, the position shifts 25 m backward while the clock stays accurate. They produce **byte-equivalent input values** when timing is hidden. The interval for the signed change is −55 to +5 m for both, so neither earns a direction. An independently known position time with 100 ms uncertainty produces −5 to +5 m for the stale version and −30 to −20 m for the shifted version. The latter gains camera support after 2.41 s. The intervals cover only the timing contribution under the stated velocity model.

## What changed across the camera view?

The [previous test](FRESHNESS_RESULTS.md) measured the component perpendicular to the sightline at the nominal report time. The new code keeps those alerts and averages the two contributing vectors. It can project each vector toward the middle of its possible age interval using the reported velocity component across the image. A later update averages four consecutive observations of the same discrepancy. No forecast supplies an extra vote.

The development replay matches the previous 1 Hz camera and analytical first alerts on the shared delayed and network cases. With a 25 m lateral shift and 500 ms hidden age the old score was **88/192 within 5 m**. The new first estimate achieved **130/192**, rising to **143/192** with the update. The table below uses eight different delivery histories per clip.

| Position timing | Original | Two reports | Adjusted for age | Later update |
|---|---:|---:|---:|---:|
| Accurate, receiver still allows 600 ms | 126 | 132 | 117 | 128 |
| 500 ms hidden age at onset | 84 | 97 | 129 | 140 |
| Varies uniformly from 0 to 600 ms | 109 | 121 | 126 | 139 |
| 500 ms hidden age plus two seconds of silence | 82 | 92 | 120 | 137 |

Each count is out of 192. Credit requires a verified optical association, no early alarm, silent matched control and first signed vector within 5 m of the imposed right/up shift. Misses remain in the denominator. In the delayed condition, 158 first detections qualified for a vector comparison. Median error fell from 4.89 to 3.30 m at the same 2.26 s median delay. The adjusted estimate gained 49 successes and lost four relative to the original. A later estimate was available for 138 of the 158. Retaining the first adjusted vector for the remainder produced a median error of 2.73 m at a median decision time of 4.38 s. These medians condition on verified detections. Delivery delays exclude image processing and computation.

When timestamps are trustworthy, the unadjusted pair can be better. The exploratory depth model assumes no range jump and a fresh baseline. It achieved 128/192 on delayed cases and 133/192 on fresh cases. Avoid applying this model to unknown along-track errors.

## What changes along the flight path?

An actual 25 m shift along velocity often moves only a few metres across the MicaPlex view. The report check integrates mean endpoint velocities and compares the last two positions against two to four earlier positions. Each measurement time can move independently within its stated uncertainty. A direction requires the entire resulting interval to exceed an allowance and both new positions to agree on sign. The interval around the midpoint can be much larger than 5 m.

| Timing supplied for a 500 ms delay | Forward | Backward | Within 5 m, forward / backward | Clean alerts |
|---|---:|---:|---:|---:|
| Snapshot time assumed exact | 12 | 12 | 0 / 0 | 163 |
| Allow up to 600 ms hidden age | 0 | 173 | 0 / 0 | 0 |
| Independent 250 ms source bucket | 74 | 160 | 70 / 79 | 0 |
| Independent 100 ms source bucket | 163 | 176 | 129 / 130 | 0 |
| Independent 50 ms source bucket | 175 | 175 | 147 / 145 | 0 |
| Incorrectly label the snapshot accurate to 100 ms | 8 | 42 | 0 / 0 | 133 |

These are **report consistency** outcomes. Each direction and the shared clean control have 192 trials. A correct direction requires a signed first indication after onset and silence on the paired control. The receiver never learns the true sign. Under broad timing uncertainty a forward shift can cancel the apparent lag. A backward shift adds to the lag, so the sign can survive even when the estimated distance is badly biased. The median error on those 173 backward detections was 19.47 m.

The source timing experiments simulate upstream metadata by enclosing the true measurement in a time bucket, capping the upper edge at the snapshot time. The receiver gets only that upper edge and the bucket width. All cases still have one scheduled position per second, identical network delivery and the same 15% random loss model. This scenario needs independent measurement timing in the source. A lower configured uncertainty by itself caused 133 false indications.

The standard optical alarm supported just one of the 384 along-track shifts in the 100 ms condition. In a separate set of straight broadside crossings the same camera rule responded to 47/48 in each direction. The difference is largely geometric. A single station looking down the runway has little sensitivity to range.

## What evidence can the camera add?

The [direction test](SUPPORT_PLAN.md) projects the reported motion direction into the camera plane and measures the component of the observed offset along it. It uses the least favorable projection over possible exposure times. The primary rule requires a mean greater than 3 m across three linked positions beginning at the proposed change. This smaller threshold is conditional on the velocity indication. The two checks share reported positions and cannot be treated as statistically independent.

On new histories with the 100 ms timing bucket this supported 70 forward and 61 backward shifts out of 192 each. It also produced nine responses on 192 controls with a 4 m/s velocity bias. The [additional boundary test](BOUNDARY_PLAN.md) checks the adjacent positions straddling the proposed change. It requires more than 6 m beyond what the timing range and ±5 m/s velocity bias could explain.

| Further replay, 192 per condition | False alerts before → after boundary test | Forward supported | Backward supported |
|---|---:|---:|---:|
| 500 ms hidden age, 600 ms allowance | 0 → 0 | 0 | 54 |
| Independently preserved 100 ms bucket | 0 → 0 | 81 | 58 |
| Independently preserved 50 ms bucket | 0 → 0 | 92 | 58 |
| Variable age, 100 ms bucket | 0 → 0 | 74 | 52 |
| 100 ms bucket, +4 m/s velocity bias | 3 → 0 | 64 | 58 |
| 100 ms bucket, doubled report noise | 6 → 1 | 56 | 49 |
| Incorrectly claim 100 ms precision | 35 → 31 | 1 | 91 |
| 1.4 s hidden age, 600 ms allowance | 95 → 95 | 0 | 47 |

The table compares both rules on the same further histories. Direction counts use the added check. Under 100 ms timing the additional check reduced forward detections from 87 to 81 and retained 58 backward detections. It supported 118 forward and 119 backward changes of 50 m. For 25 m, 65 forward and 43 backward estimates were also within 5 m. One of 192 purely lateral changes drew a response along travel. With 1.4 s of unaccounted age, 20 forward cases produced the opposite sign. Treat timing outside the validated envelope as unresolved.

**Using other aircraft as a clock is conditional.** The optional nine-reference experiment on the first replay set estimated a shared age change from other aircraft in synchronized snapshots. It recovered 109 forward and 114 backward shifts, with 101 and 103 within 5 m. When only the target was stale, 91/192 clean controls triggered. The diagnostic is off by default. Do not infer a shared clock from positions appearing in the same API response.

## Streaming and interpretation

Use the [1 Hz input schema](FRESHNESS_RESULTS.md#run-the-1-hz-comparison). Supply position epochs in `position_t` and per-fix bounds in `age_uncertainty_s`. Include time-aligned `velocity_enu_mps` or ground speed, track and climb in SI units. Missing velocity disables the motion check. Use `--position-sigma-m 6` to double the nominal motion allowance for a noisier source. This does not change the optical threshold. Run the following from the repository root, replacing the example ID and file with a normalized stream. Omitting the filename reads standard input.

```sh
python -m airwatch.sparse_boundary --id DEMO --events demo_1hz.jsonl
python -m airwatch.sparse_motion --id DEMO --events demo_1hz.jsonl
```

* `alert` is the original optical decision. `paired_right_up_m` averages two projections. `center_right_up_m` applies the midpoint correction. Check `rolling_count` for four before using the four-report update. The table allows the update within four seconds of the first alert on the same link. `refined_right_up_m` is the exploratory radial model when `uses_depth_assumption` is true.
* `motion.flag` is a signed consistency indication. Inspect `timing_interval_m`, `timing_half_width_m` and `estimate_m`. Positive means forward. The midpoint is conditional. A broad interval makes a precise magnitude unreliable. `nominal_flag` is the intentionally timing-blind comparison. Report consistency alone can trigger without any visual track.
* The boundary adapter also reports `motion.abrupt` and `direction_checks`. Only `joint` on the third observation denotes the primary combined result. A missing check or silence can reflect loss, geometry or weak evidence. The camera component supports a direction and cannot measure the full along-track magnitude.
* For the experimental reference hypothesis, pass at least three distinct `--reference-id` arguments to `sparse_motion` with other synchronized reports on the same input. Exact shared position epochs and enough delivered matches are required. The result appears separately as `shared_cache_hypothesis`.

## Scope and reproducibility

All studies are local, synthetic and diagnostic. They cannot establish spoofing, jamming, malicious intent or operational false-alarm rates. A timing artifact, velocity fault, bad association, sensor bias or real maneuver may explain a disagreement. The algorithms assume an established history before an abrupt change. Constant pre-existing errors and gradual drift need separate evaluation.

The [first design](SPARSE_PLAN.md) has 24,480 scenario outcomes including development replays and analytical crossings. The next two studies each have 9,216. These 42,912 outcomes reuse clips, controls and histories across methods. They are not independent flights. Seeds 0–7 reproduce prior cases, 128–135 test the first comparison, 256–263 test camera direction, and 384–391 compare the additional boundary rule. Each study has a compressed outcome archive beside its summary. The audits require standard Python and the committed source manifests and tables.

[First comparison](metrics/sparse_928/summary.csv) · [Camera support](metrics/support_929/summary.csv) · [Boundary test](metrics/boundary_930/summary.csv)

```sh
python -m airwatch.sparse_report
python -m airwatch.sparse_support_report
python -m airwatch.sparse_boundary_report
python -m unittest airwatch.test_sparse_motion airwatch.test_sparse_trials airwatch.test_sparse_boundary
python -m airwatch.sparse_figure
```

To regenerate all outcomes, use the local Cadence836 observation cache and new output filenames and folders. The small demo runs without that cache.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.sparse_trials "$r/Cadence836" "$r/old.gz" --start 0 --profiles late fresh
python -m airwatch.sparse_trials "$r/Cadence836" "$r/new.gz"
python -m airwatch.sparse_report --publish "$r/old.gz" "$r/new.gz" "$r/rebuilt928"
python -m airwatch.support_trials "$r/Cadence836" "$r/support.gz"
python -m airwatch.sparse_support_report --publish "$r/support.gz" "$r/rebuilt929"
python -m airwatch.boundary_trials "$r/Cadence836" "$r/boundary.gz"
python -m airwatch.sparse_boundary_report --publish "$r/boundary.gz" "$r/rebuilt930"
```
