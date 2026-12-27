# How much displacement is there at the first alert?

The [follow-up study](BRIDGE_RANGE.md) tests 25 estimators up to 210 m and checks what happens when a few reports are older than the assumed limit.

**The estimator learned the size range of the training examples.** On 1,802 first backward candidates with 10–120 m shifts, the projected estimate cut mean absolute error from 40.87 to 21.56 m. With 125–180 m shifts and the same nuisance draws, its error rose to 44.54 m, worse than the physical midpoint's 34.68 m. An estimator can improve on familiar displacements and still hide how far a report is wrong.

This compares estimates on each [frozen first decision](BACKWARD.md). It does not change when the detector fires. All inputs are synthetic. No operational alarm default changed.

[Point errors](metrics/pulse/bridge_size.csv) · [Matched changes](metrics/pulse/bridge_size_pairs.csv) · [Intervals](metrics/pulse/bridge_band.csv) · [Exploratory envelope](metrics/pulse/bridge_envelope.csv) · [Frozen models](metrics/pulse/bridge_size.json)

## Run a local comparison

```powershell
python -m airwatch.bridge_size_stream --demo -110 --delay 1.8
python -m airwatch.bridge_size_stream --demo -110 --delay 0.8
python -m airwatch.bridge_size_stream --demo 0 --delay 2.6 --policy standard
```

The first replay sees a 55 m/s straight pass. At 8.2 s it estimates −97.62 m, available at 8.64 s, with a broad −210.15 to −41.90 m range. The second replay misses the same true shift with less delay. The third produces a backward candidate on an unchanged track when delay exceeds its assumed limit. The uncertainty check leaves its direction unresolved.

Input also accepts `--events file.jsonl --id ID` or `--events - --id ID` with the [local camera and report protocol](API_HIDDEN.md). The CLI prints the projected point, alternative estimates and interval on the first backward candidate. A prior forward decision ends the episode with the original forward estimate and no backward interval. It never substitutes a later, more favorable detection.

## Changing only the size of the displacement

Both tests use the same 10,800 control histories and 10,800 shifted histories in each direction. All 117,953 linked control records matched exactly. The challenge changes the target amplitude of both signed arms. The gradual profile reaches that amplitude over five seconds, so a first observation during growth can be smaller. The camera sees the original trajectory throughout.

The expanded physical bridge produced **35 control alerts** in both tests. Its 1,802 backward candidates on the first panel and 6,352 on the second include false, early and unverified decisions. MAE is measured over all such candidates. The within-5 m count has a stricter definition. It requires a verified backward first alert on the initially backward arm, a real current displacement beyond 10 m, a quiet paired control, a backward estimate beyond 10 m and an error no larger than 5 m. The denominator for that count is **all 10,800 initially backward histories**.

| Estimate | 10–120 m MAE | Within 5 m | 125–180 m MAE | Within 5 m |
|---|---:|---:|---:|---:|
| Age midpoint | 40.87 | 112 | 34.68 | 480 |
| Nearest edge | 32.65 | 179 | 69.30 | 174 |
| Uniform size up to 120 m | 23.82 | 188 | 47.18 | 232 |
| Uniform size up to 200 m | 36.35 | 118 | 27.91 | 694 |
| Previous motion network | 23.76 | 214 | 52.23 | 65 |
| Huber regression | 21.94 | 268 | 45.29 | 198 |
| Estimated elapsed time | 22.36 | 275 | 44.22 | 365 |
| Median of three learned estimates | 21.55 | 271 | 45.59 | 193 |
| Median projected onto the age range | 21.56 | 273 | 44.54 | 278 |

The projected point reduced MAE by 19.31 m (paired SE 1.05) on familiar sizes and increased it by 9.86 m (0.99) on larger sizes. Its signed error on the large panel was +42.49 m, systematically pulling backward discrepancies toward zero. On the familiar panel only 1,731 backward shifts met the support criteria. None of the 2,700 trials in the 10–25 m band yielded a supported estimate within 5 m. Target size, timing and optical linkage all affect which cases trigger.

### Does the estimate move with the true change?

Of 1,701 supported backward histories in common, 1,041 had the same first comparison epoch, exposure, reported velocity and ray normal in both replays. Their average true increase in backward displacement was 74.39 m. Earlier link histories can differ. The table measures the increase in the estimated magnitude on these same releases. It cannot describe missed tracks.

| Estimator | Mean inferred increase | Fraction of true increase ± paired SE |
|---|---:|---:|
| Physical midpoint | 74.41 m | 100.02 ± 0.09% |
| Previous motion network | 16.59 m | 22.31 ± 0.40% |
| Huber regression | 47.66 m | 64.07 ± 0.42% |
| Estimated elapsed time | 58.17 m | 78.20 ± 0.41% |
| Projected median | 51.24 m | 68.88 ± 0.69% |

The midpoint preserves changes especially well because the same velocity allowance cancels in a matched difference. That leaves the separate problem of estimating the unknown offset in a single real observation.

## Uncertainty under a change of size distribution

The target was 90% coverage on first backward alerts. Coverage requires the true current displacement and, for an unverified match, zero as well. A resolved backward call requires the full range to fall below −10 m. Wrong calls include unverified matches and any true current displacement at or above −10 m. Coverage is conditional on triggering.

| Interval | Familiar coverage | Mean width | Wrong / resolved | Large coverage | Mean width | Wrong / resolved |
|---|---:|---:|---:|---:|---:|---:|
| Fixed radius | 83.41% | 73.95 m | 27 / 1,644 | 38.71% | 73.95 m | 27 / 6,283 |
| Learned scale | 87.96% | 80.57 m | 17 / 1,498 | 35.85% | 72.41 m | 17 / 6,133 |
| Group maximum | 95.89% | 105.00 m | 3 / 1,138 | 55.24% | 94.37 m | 3 / 5,704 |
| Physical span | 90.12% | 137.56 m | 26 / 1,564 | 91.11% | 143.16 m | 26 / 6,077 |
| Exploratory envelope | 99.06% | 153.89 m | 3 / 1,100 | 95.43% | 159.64 m | 3 / 5,612 |

Fixed uses a single radius. Learned scale combines optical uncertainty with the fitted half-width of the middle 80% range. Group calibration takes the largest normalized error per nonempty clip-seed group before selecting the 90th percentile. Physical calibration expands the age span by the 90th percentile of excess error in units of optical uncertainty. All use independent calibration timing draws and finite-sample ranks.

After observing the collapse in coverage on larger sizes, I added the smallest interval containing both the physical and group ranges as an exploratory replay default. Its high coverage comes with ranges around 155 m wide. It had at least one miss in 10 of 381 nonempty groups on familiar sizes and 169 of 1,042 on large sizes. These are retrospective comparisons on the panels that motivated it. They require a fresh test. Use `--band physical` or `--band group` to inspect either component.

## Method

The physical interval starts at the multi-ray signed residual and adds up to the assumed extra seconds times reported speed. The midpoint takes half that allowance. The edge takes all of it. The two uniform alternatives average the feasible endpoints after intersecting with a displacement-size limit, falling back to the nearest edge when there is no overlap. These are sensitivity checks, since the actual size limit is unknown.

The previous motion network is frozen. Huber regression estimates a correction to the midpoint using the 102 motion inputs and eight observed summary values. A separate 32-unit tanh network predicts residuals divided by speed at the 10th, 50th and 90th percentiles from the 72 optical and timing features. Its central estimate converts predicted seconds back to metres. Training includes controls and assigns zero to unverified links. The projected median clips the median of these three learned points to the physical range. No identifier, hidden delay, true change time or future frame enters inference.

* **Standard** uses a 1.8 s physical bridge. On this 2.8 s challenge it raised 1,493 control alerts. The magnitude comparison cannot repair a bad timing assumption.
* **Expanded** uses the 2.8 s physical bridge and is the replay default. Both the level and integrated motion residual must clear the allowance.
* **Guard** retains the previous constrained network's 2.8 s decision. It produced 11 control alerts and 1,134 supported backward shifts on the familiar panel. The projected point reduced MAE from 22.29 to 19.55 m across 1,157 first backward candidates.

The [earlier-panel check](metrics/pulse/bridge_size_transfer.csv) uses ten archives and includes [interval performance](metrics/pulse/bridge_band_transfer.csv). On the previous extended test, the expanded bridge kept its 1,593 supported shifts. Their MAE dropped from 37.86 to 21.20 m and the within-5 m count increased from 96 to 223. Across all candidates the projected point beat the midpoint on only three of ten earlier panels. The dynamic panel includes sign reversals. Here support specifically requires a backward call on the initially backward arm. Earlier arm counts also included correct forward calls after reversal.

### Sampling and validation

The fit and calibration sets use separate timing seeds 867000–867047 and 868008–868055 with 14 development clips. Each contains 18,144 histories. The expanded bridge yielded 1,556 training and 1,432 calibration candidates. Test seeds 869004–869123 use ten disjoint DA62 and A320neo clips. Each test panel contains 32,400 histories of up to 16 simulated seconds. The familiar panel weights the four 10–25, 25–45, 45–65 and 65–120 m bands equally. The other uses the same random quantile mapped to 125–180 m.

The nine conditions cover unchanged timing, simultaneous onset, pre-existing lag, displacement two seconds before or after lag onset, correlated wandering lag, a 2.5 s outage with doubled velocity drift, hidden queueing and gradual changes. The 1 Hz feed includes 15% snapshot loss, repeats, delayed and superseded messages and rounded position ages. Simulated static references correct yaw. Paired standard errors use ten blocks of twelve complete test seeds. Repeated clips and matched arms are kept together within a draw. This measures timing variation on fixed imagery and excludes uncertainty about new sites or training runs.

On 27 December 2026 all four archive writers started at 05:00:08 UTC. Fit finished at 05:03:50 (3 min 42 s), calibration at 05:03:47 (3 min 39 s), familiar test at 05:06:20 (6 min 12 s) and large test at 05:06:18 (6 min 10 s). These are overlapping wall times, separate from simulated duration.

Sequential replay of the first four familiar seeds gave 1,080 histories per rule. Standard, expanded and guard produced 167, 41 and 27 backward candidates. First indices agreed with the frozen detectors. All nine point estimates and the two envelope endpoints matched batch calculations to 0.00001 m. CPU p95 per comparison under concurrent load was 2.21, 1.61 and 1.65 ms over 10,487, 10,946 and 10,995 calls. This excludes vision, rendering, matching and I/O.

## Reproduce

The demos use the published models. Full regeneration needs the [previous synthetic archives](BACKWARD.md) and Cadence836 cache. Use fresh output paths. The four generation commands can run concurrently in different folders.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
foreach ($split in 'fit','cal','held','large') {
    python -m airwatch.bridge_size_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.bridge_size_results "$d" "$d/bridge_size_transfer.csv" "$d/bridge_band_transfer.csv" --transfer --train --model "$d/bridge_size.json"
python -m airwatch.bridge_size_results "$d" "$d/bridge_size.csv" "$d/bridge_band.csv" --model "$d/bridge_size.json"
python -m airwatch.bridge_size_pairs "$d" "$d/bridge_size_pairs.csv"
python -m airwatch.bridge_envelope "$d" "$d/bridge_envelope.csv"
python -m airwatch.bridge_size_check "$d"
python -m unittest airwatch.test_bridge_size
```

The paired, envelope and sequential checks use the published weights. Model generation and the main tables above use a separate local output path.
