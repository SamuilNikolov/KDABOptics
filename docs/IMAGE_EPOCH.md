# Comparing a camera with the original position time

**The meaning of the timestamp mattered more than the 1 Hz update rate in this experiment.** A camera and velocity check using a simulated position measurement timestamp with 50 ms jitter produced no false calls in 10,800 unshifted histories. Feeding it the API timestamp instead produced 2,998 false calls on the same histories, a paired increase of 27.76 percentage points (block SE 0.29). Both tests used the same decision rule and calibration.

There was a major cost. The rule missed almost every A320neo displacement in these views. The narrower angle between the jet's motion and the line of sight made distance hard to measure. This is an instrumentation experiment. There is no assumption that a live receiver or API supplies such a clock, and no change to the tower or live defaults.

[All measurements](metrics/pulse/image_epoch.csv) · [Paired changes](metrics/pulse/image_epoch_pairs.csv) · [Thresholds](metrics/pulse/image_epoch.json) · [Without the measurement timestamp](CLOCK_TRANSFER.md)

## Reproduce the distinction

The [geometry follow-up](IMAGE_GEOMETRY.md) tests whether stronger motion evidence can recover the missed jet approaches under the same timing conditions.

For feeds with only intermittent measurement timestamps, see the [missing timestamp comparison and replay reader](IMAGE_SPARSE.md).

```powershell
python -m airwatch.image_epoch_stream --demo 0 --lag 2.8
python -m airwatch.image_epoch_stream --demo -55 --lag 2.8
python -m airwatch.image_epoch_stream --demo -55 --lag 2.8 --missing
```

In this exact side view, the first command stays quiet. The second reports −55 m at release 6.6 s using the exposure at 3.2 s. The third abstains because the original timestamps are unavailable. The demo supplies exact stamps and uses the 50 ms cutoff. It does not simulate the full experiment.

With no demo argument, supply one ordered JSON object per line on standard input. A single episode has one reported aircraft, one fixed camera and up to 20 seconds of local time. Deliver images first on ties. Images have `arrival`, `t` (exposure) and `objects`, an array of up to three unit bearings with positive integer track numbers in the form `[east,north,up,track]`. Empty images are valid. Use a fresh number if a track restarts. Reports have `release`, `api`, `sample` (nullable), `point` (three camera-relative ENU metres), and `velocity` (ENU m/s). Both release and API times must advance. Sample times can retreat. The reader never substitutes an API time for a missing sample. The profile selects thresholds and uncertainty only. The caller supplies the actual timestamps.

## Timing sensitivity

Each row uses 10,800 controls plus 10,800 forward and 10,800 backward histories. The table uses the agreement rule and the stricter calibration. Each cell with two counts gives **forward / backward**. Supported calls have the right visual associations, true and predicted displacements beyond 10 m in the correct direction, and no call in the paired control. The 5 m column counts supported calls within 5 m of the shift at that release.

| Timestamp | Calibration | False controls | Supported | Within 5 m | Supported MAE (m) |
|---|---|---:|---:|---:|---:|
| Exact simulation time | Matched | 1 | 1,993 / 2,235 | 1,427 / 1,615 | 5.98 / 5.81 |
| 20 ms | Matched | 0 | 1,946 / 2,170 | 1,378 / 1,591 | 6.04 / 5.93 |
| 50 ms | Matched | 0 | 1,968 / 2,156 | 1,263 / 1,420 | 6.40 / 6.19 |
| 100 ms | Matched | 12 | 1,841 / 2,036 | 938 / 1,070 | 7.37 / 7.38 |
| 200 ms | Matched | 53 | 1,527 / 1,645 | 520 / 571 | 10.04 / 9.62 |
| 200 ms | Fixed at 50 ms | 790 | 2,597 / 2,677 | 729 / 821 | 16.75 / 14.61 |
| 50 ms plus loss | Matched | 4 | 470 / 532 | 239 / 301 | 14.63 / 13.70 |
| 50 ms plus 300 ms clock step | Fixed at 50 ms | 95 | 1,877 / 2,113 | 427 / 540 | 11.00 / 10.39 |
| API time | Fixed at 50 ms | 2,998 | 636 / 1,345 | 299 / 475 | 10.50 / 10.47 |
| API time | Matched | 154 | 0 / 661 | 0 / 26 | — / 76.22 |

At 50 ms, the reader issued 1,968 forward and 2,157 backward calls. One backward call failed verification or the signed threshold. Supported coverage was 18.22% and 19.96% (SE 0.76 and 0.69 percentage points). In the 10–25 m group only 119 of 2,700 were supported in each direction. A low error on selected calls does not imply good coverage.

The DA62 accounted for 1,966 and 2,156 supported calls in 6,480 histories per direction. Only 146 of 4,320 A320neo histories in either direction had even one eligible pair, with two forward and zero backward successes. On unshifted jet reports, over 92% had a delivered exposure with the intended aircraft, but the median projected fraction of motion on target bearings was roughly 0.10–0.12. The minimum was 0.15. Camera placement, speed, weather and aircraft type vary together here. These results cannot isolate an airframe effect.

## How the checks work

- Pick the nearest already delivered exposure within 67 ms of the supplied position time. Resolve ties toward earlier exposures. Lock the match at release. Project the position to exposure time using the reported velocity.
- Rank positive-depth bearings by transverse distance. Require a gap below 200 m, more than 8 m of separation from the runner-up, speed 8–90 m/s, and at least 15% of motion perpendicular to the bearing. The ray estimate projects the position onto the transverse velocity direction and divides by that fraction.
- For paired tests require the previous released report to link to the same track, API spacing 0.25–4.5 s, sample spacing within ±6 s and direction cosine above 0.94. The motion estimate subtracts integrated mean reported velocity from the observed position change, projected onto the mean direction. A backdated sample is allowed. A displacement present in both reports may cancel.
- Score each estimate by the excess beyond 10 m divided by its assumed error scale. Agreement takes the weaker score when signs match. Blend averages the scores when signs match. Both return the inverse-variance weighted point as a heuristic. The errors share inputs. Persistent requires two same-sign ray scores and a newer exposure. The motion-only score still requires a visual pair.
- Select the first strict crossing of either sign. Neither target labels nor the true time enter the reader. Evaluate associations and the current injected shift afterward. At 50 ms, motion alone supported 2,204 / 2,564 with 13 false controls. Ray alone supported 3,837 / 3,589 with 145 false controls.

## Experiment design

Use 64 calibration seeds (881000–881063), 14 training clips and nine scenarios for 8,064 controls. Calibrate the episode maximum absolute scores with nominal tails of 0.1% or 0.5%. The 40 fit seeds were reserved and unused. Test on 120 other seeds (882000–882119) and ten other clips. Reuse the same images and reports across clock conditions and signs. Keep all scenarios together in each of ten blocks of 12 seeds when estimating uncertainty. The block SE measures timing and noise variation on reused scenes. Zero observed false alerts cannot establish a zero field rate.

The synthetic 1 Hz API drops 15% of snapshots at random, can duplicate deliveries and introduces variable arrival delay. The scenarios include existing lag, abrupt or wandering lag, queueing, an outage and a gradual shift. Extra lag is drawn from 0.1–4.8 s and can be inactive. The velocity epoch follows a random fraction of added lag or switches between fresh and delayed. The four shift bands cover 10–120 m. Signs refer to reported position relative to the visible aircraft. The CSV release time is measured from clip start.

Clock noise is Gaussian clipped at three standard deviations with 10 ms rounding and random phase. The coarse test rounds to 250 ms. Loss removes 25% randomly plus a two-second interval. Bias adds ±150 ms. Jump adds ±300 ms at the transition. Pulse uses the upstream report pulse. API uses the timestamp available after caching and rounded age. Neither proxy guarantees the position's measurement time. Matched calibration recomputes thresholds for each condition. Fixed calibration keeps both the 50 ms thresholds and error model.

## Rebuild

Use the local Cadence836 synthetic camera cache as in the [earlier study](BRIDGE_DELAY.md). Use new paths for aggregate files.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
foreach ($split in 'cal','test') {
    python -m airwatch.image_epoch_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.image_epoch "$d" "$d/image_epoch.json"
python -m airwatch.image_epoch_results "$d" "$d/image_epoch.csv" "$d/image_epoch_pairs.csv" --model "$d/image_epoch.json"
python -m airwatch.image_epoch_check "$d" --model "$d/image_epoch.json"
python -m unittest airwatch.test_image_epoch
```

On 27 December 2026 UTC the overlapping tape jobs ran from 06:03:05 to 06:03:38 (fit), 06:03:57 (calibration) and 06:04:08 (test). Calibration took five wall seconds and evaluation took 17. Each synthetic episode contains up to 16 seconds of report releases. The first four test seeds reproduced all first calls and distances sequentially over 1,080 histories (0 / 55 / 56 issued). CPU p95 was 0.21 ms across 13,710 report calls, excluding frame ingestion, rendering, detection and I/O. Additional one-seed checks for missing stamps and API-time persistence also matched.
