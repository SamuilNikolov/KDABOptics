# When the aircraft is farther behind than the training examples

The [follow-up delay study](BRIDGE_DELAY.md) measures how many false confirmations can be avoided when a report may be older than expected.

**Pooling small and large shifts improved the displacement estimate, with a cost on small shifts.** On a new 10–210 m synthetic test, the error at 4,575 first backward candidates fell from 41.58 to 27.31 m. The number of supported backward estimates within 5 m rose from 370 to 621 across **10,800** backward histories. The same estimator produced only 13 such results among 2,700 shifts in the 10–60 m band.

The [earlier study](BRIDGE_SIZE.md) found that learned estimates compressed large changes. This study keeps the same 1 Hz report processing, optical links, 2.8 s physical test and first candidate. It compares 25 amount estimators. No live alert or tower default changed. A mismatch cannot establish its cause.

[Point errors](metrics/pulse/bridge_range.csv) · [Intervals](metrics/pulse/bridge_range_interval.csv) · [Matched sizes](metrics/pulse/bridge_range_pairs.csv) · [Earlier panels](metrics/pulse/bridge_range_transfer.csv) · [Earlier interval tests](metrics/pulse/bridge_range_interval_transfer.csv) · [Weights](metrics/pulse/bridge_range.json)

## Try one local episode

```powershell
python -m airwatch.bridge_range_stream --demo -160 --delay 1.8
python -m airwatch.bridge_range_stream --demo -110 --delay 0.8
python -m airwatch.bridge_range_stream --demo 0 --delay 2.8
```

The first demo estimates −144.56 m at the 8.2 s comparison. Its interval of −260.15 to −73.51 m shows how much uncertainty remains. The second misses a real shift. The third stays quiet on a delayed but unshifted aircraft. Use `--events file.jsonl --id ID` or `--events - --id ID` for the same [short local input format](API_HIDDEN.md). A forward decision still uses the original estimator. Only backward decisions have the new interval and alternatives.

## The effect of the training range

The original fit had 1,556 backward candidates from 10–120 m experiments. The wide fit had 4,855 from 10–210 m experiments. The pooled fit used all 6,411, with no resampling. The elapsed-time network learns the difference between the target and the apparent optical displacement divided by reported speed. It predicts three percentiles. The central estimate converts the predicted residual back to metres. The residual can absorb several sources of error. It is not an independent measurement of the report's age.

Mean absolute error is in metres over **all first backward candidates** on each panel, including false and unverified calls. Within 5 m requires a correct backward estimate beyond 10 m at a verified first backward candidate with a quiet paired control. Misses and abstentions count against the total. These counts precede interval-based abstention.

| Estimator | Earlier 10–120 m | Earlier 125–180 m | New 10–210 m | New within 5 m / 10,800 |
|---|---:|---:|---:|---:|
| Physical midpoint | 40.87 | 34.68 | 37.61 | 316 |
| Original projected median | 21.56 | 44.54 | 41.58 | 370 |
| Original elapsed time | 22.36 | 44.22 | 41.61 | 367 |
| Wide Huber | 42.25 | 19.85 | 28.41 | 560 |
| Wide elapsed time | 39.34 | 19.12 | 26.98 | 699 |
| **Pooled elapsed time** | **29.82** | **22.71** | **27.31** | **621** |
| Pooled fixed unit response | 30.66 | 34.29 | 35.40 | 379 |

The replay uses pooled elapsed time because it retained more accuracy on the earlier small shifts than the wide fit. This was an exploratory choice after comparison. On the new test, its paired improvement was 14.27 m (SE 0.48) over the original projected median and 10.30 m (0.77) over the physical midpoint. It gained 2.32 percentage points within 5 m (SE 0.24) over the original. Compared with the original on ten earlier panels, its average error improved on seven and worsened on three. On the original 10–120 m test it **lost 8.25 m** (SE 0.96).

The new panel produced 56 first control alerts in either direction across 10,800 control histories. Before interval checks, 4,460 backward shifts were supported. Of those, 2,941 were DA62 and 1,519 were A320neo. Both types and the viewpoints differ from training. These are fixed synthetic scenes.

| Target band | Supported | Within 5 m | Mean signed error at backward candidates |
|---|---:|---:|---:|
| 10–60 m | 302 | 13 | −42.47 m |
| 60–110 m | 924 | 130 | −13.38 m |
| 110–160 m | 1,458 | 239 | +6.10 m |
| 160–210 m | 1,776 | 239 | +21.38 m |

Each row contains 2,700 backward histories. A negative error here means the estimate placed the report too far behind. The mean bias across the entire test was only +4.35 m. That average conceals substantial errors in opposite directions.

### Absolute error versus tracking a change

The fixed-response regressions multiply the physical midpoint by 0.5, 0.75 or 1 and fit a Huber correction from elapsed spans, counts, reported velocity changes, speed, turn and gaps at three lags. The correction sees no direct position gap. At fixed timing and velocities, the slope sets how much of a change in the midpoint passes through to the output.

In the earlier 1,041 matched comparisons, the true average increase was 74.39 m. The original projected median followed 68.88% of this increase, the pooled time model followed 82.31% (SE 0.57 points), and the pooled unit-response fit followed 100.02% (0.09). Preserving a change does not solve the unknown absolute offset. The paired calculation requires the same exposure, comparison time, camera normal and velocity at release. Earlier histories may differ.

## Independent timing check

[Training comparison](metrics/pulse/bridge_mix.csv) · [Timing intervals](metrics/pulse/bridge_mix_interval.csv) · [Paired changes](metrics/pulse/bridge_mix_pairs.csv)

We froze the pooled model and tested two more sets of 32,400 histories on seeds 873000–873119. One used a uniform 0.1–2.8 s extra age draw. The other mapped the **same percentile** into three ranges with 70% probability on 0.1–0.6 s, 25% on 0.6–2.8 s and 5% on 2.8–3.6 s. These are sensitivity assumptions. Neither distribution comes from rooftop measurements. Sizes, velocity errors, optical observations and scenarios were matched. Changing the lag can change which reports arrive in time.

| Metric | Uniform | Mostly short with long tail |
|---|---:|---:|
| First backward candidates across three arms | 4,314 | 3,544 |
| Original projected MAE | 42.77 m | 57.41 m |
| Pooled time MAE | 25.55 m | 33.55 m |
| Wide time MAE | 24.81 m | 29.97 m |
| First control alerts either way / 10,800 | 19 | 153 |
| Resolved backward controls / 10,800 | 5 | 74 |
| Supported after resolution / 10,800 | 3,453 | 2,526 |
| Within 5 m after resolution / 10,800 | 550 | 370 |
| Combined interval coverage | 99.40% | 94.81% |
| Combined mean width | 175.76 m | 172.55 m |

Resolution uses the pooled interval below. The paired change in resolved backward controls was +0.64 percentage points (SE 0.14). Supported resolutions fell by 8.58 points (0.55). At the 540 control histories with a potential extra delay above 2.8 s, **74 resolved as backward**. These accounted for all 74 false backward resolutions. Intervals covered only 62.83% of the 460 backward candidates in this stratum. The draw is a scenario parameter for evaluation. Actual hidden age varies by profile, including one with no extra age. No inference method sees this draw. A high overall coverage rate can mask a failure exactly where freshness is hardest to establish.

### Does training on larger shifts alone explain the improvement?

Using the earlier 48 training seeds, we kept the nuisance draws and replaced each size by the same percentile within its corresponding broad bin. We required identical unshifted observations and selected the same 1,037 first backward comparisons with matching epoch, velocity, exposure and camera normal in both runs. Prior histories can differ. On uniform test timing, the matched time model **worsened** from 49.64 to 50.79 m (paired difference 1.15 m, SE 0.35). On mixed timing it worsened from 65.64 to 66.62 m (0.98 m, SE 0.73). Training on all 3,164 broad candidates from those same seeds gave 26.82 and 34.41 m. Restricting training to shared decisions changes the population. The experiment cannot separate sample size from selection, and gives no evidence that relabelling the range alone is sufficient.

## Uncertainty and limitations

The [previous exploratory interval](BRIDGE_SIZE.md) was fixed before this broader test. It covered 4,391/4,575 first candidates (95.98%, SE 0.51 points) with mean width 162.42 m. It resolved 3,637 backward calls with no incorrect direction in this panel, yet 100 of 784 groups with a candidate had at least one interval miss. Coverage is conditional on triggering. The experiments do not establish rooftop accuracy.

For each new point method we calibrated absolute residuals on independent timing seeds, using observations individually or the maximum over first candidates per nonempty clip-seed group. The finite-sample 90th percentile sets each radius. The larger of the two group radii gave the pooled time model 93.14% coverage with a 142.08 m mean width on the broad test. The replay takes the smallest interval containing that range and the physical age range with its existing error allowance. It declares the backward direction only if the entire interval is below −10 m. The timing check above evaluates this combined rule.

## Reproduction

Run with the [prior local archives](BRIDGE_SIZE.md), including the Cadence836 clip cache. Use fresh filenames for generated models and CSV files. Commands creating different archive folders may overlap.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
foreach ($split in 'fit','cal','held') {
    python -m airwatch.bridge_range_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.bridge_range_results "$d" "$d/bridge_range.csv" "$d/bridge_range_interval.csv" --paired "$d/bridge_range_pairs.csv" --train --model "$d/bridge_range.json"
python -m airwatch.bridge_range_results "$d" "$d/bridge_range_transfer.csv" "$d/bridge_range_interval_transfer.csv" --transfer --model "$d/bridge_range.json"
foreach ($split in 'fit','uniform','tail') {
    python -m airwatch.bridge_mix_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.bridge_mix_results "$d" "$d/bridge_mix.csv" "$d/bridge_mix_interval.csv" "$d/bridge_mix_pairs.csv"
python -m airwatch.bridge_range_check "$d"
python -m unittest airwatch.test_bridge_range airwatch.test_bridge_size
```

The mixed-age check and replay load the published range weights. The first two tables above can be regenerated with separately fitted weights. The comparison checks numerical agreement with the previous original fit on every test panel.

The wide experiment uses seeds 870000–870071 for training, 871008–871055 for calibration and 872004–872123 for testing. Each seed uses the same nine conditions and three arms as the [previous experiment](BRIDGE_SIZE.md). The 14 training clips exclude both test aircraft types. Ten test clips are reused across timing draws. Test statistics use ten blocks of twelve intact seeds, preserving the pairings among conditions, arms and methods. Their uncertainty excludes unseen sites and retraining variability.

On 27 December 2026 UTC, broad training, calibration and test generation ran concurrently from 05:08:00, finishing at 05:14:41, 05:12:38 and 05:15:37 respectively (27,216, 18,144 and 32,400 histories). Matched training generation (18,144 histories) and the two timing checks ran concurrently from 05:17:10 until 05:20:51, 05:23:19 and 05:23:20 respectively. These wall times include process startup and exclude fitting and analysis. Each history represents at most 16 simulated seconds.

Sequential verification used 1,080 histories from the first four wide test seeds. It reproduced 311 first decisions including 139 backward candidates. The selected point, five alternatives and both endpoints agreed with batch predictions to within 0.00001 m. CPU p95 was 1.37 ms across 10,064 input calls under concurrent load, excluding rendering, recognition, matching and I/O.
