# Matched recognition replay protocol

The [first analysis dataset](ANALYSIS_DATA.md) has two profiles on different takes. This follow-up compares both profiles on identical input images across **29 simulated camera pairs**. Guarded 811 supplied 222 positions to Silhouette's 101 out of 348 scheduled checks. On the same 99 successful checks, its mean absolute error along the runway fell from 6.93 m to 4.05 m. Its height error went up slightly, from 0.39 m to 0.43 m.

[Motion and type](metrics/model_pair_states.csv) · [Confusion matrix](metrics/model_pair_confusion.csv) · [Displacement results](metrics/model_pair_decisions.csv) · [Service costs](metrics/model_pair_costs.csv) · [Repeated labels](VOTE_PERSISTENCE.md)

## Coverage and accuracy

The primary schedule uses seconds 3–14 of each recording. The second schedule in the data includes all 131 query times per recording, 1.5–14.5 s at 10 Hz. Both use the position at the requested exposure. The scoring step checks which detections support the chosen track against simulator truth. No radio data, type labels or position truth are used for optical selection.

| Primary measure | Silhouette | Guarded 811 |
|---|---:|---:|
| Supported positions / 348 | 101 | 222 |
| Type calls / 348 | 53 | 166 |
| Correct type / issued | 48 / 53 | 147 / 166 |
| Wrong type / issued | 5 / 53 | 19 / 166 |
| Along error above 20 m, own estimates | 6 / 101 | 2 / 222 |
| Along error above 20 m, common estimates | 5 / 99 | 0 / 99 |
| Mean absolute forward speed error, common estimates | 2.16 m/s | 1.81 m/s |

Of 348 checks, 99 had both positions, 123 had only Guarded, two had only Silhouette and 124 had neither. Guarded was closer along the runway at **73 of the 99** shared checks. At the 45 checks where both models also issued type labels, Guarded fixed two errors and introduced none. This leaves many unmatched releases. In particular, 11 of Guarded's 19 type errors were DA42 and DA62 substitutions, with eight DA62s labeled DA42 and three in reverse. These counts are time samples of a few passes. They do not measure independent aircraft-level error.

| Weather recipe | Positions from Silhouette | Positions from Guarded | Both supplied a position | Correct / issued by Guarded |
|---|---:|---:|---:|---:|
| Cold front with rain | 0 / 96 | 49 / 96 | 0 | 37 / 37 |
| Backlight | 1 / 84 | 38 / 84 | 0 | 23 / 35 |
| Clear noon | 64 / 96 | 64 / 96 | 64 | 62 / 62 |
| Sunset | 0 / 36 | 36 / 36 | 0 | 6 / 13 |
| Three cloud layers | 36 / 36 | 35 / 36 | 35 | 19 / 19 |

Under rain, all 37 Guarded calls were correct, but **59 of 96 checks lacked a correct type release**. No direct error comparison on jointly supported rainy frames was possible. The [acquisition grid](WEATHER_LAYOUT.md) also shows that the original sunset and rainy sets used different configurations. A measured change in release rate across those two sets cannot be attributed to the weather alone.

## What changed in the 1 Hz comparison?

Each model uses the same 256 timing histories per recording. The report test is conditional on the optical track choice. A direction requires the entire residual interval to clear a ±20 m threshold. The absolute comparison uses [hypothetical independent timing evidence](PERSISTENT_GAP.md), with a combined half-width of 70 ms. It does not have that evidence for a public video.

| 1 Hz measure | Silhouette | Guarded 811 |
|---|---:|---:|
| Usable histories / 7,424 | 1,831 | 4,090 |
| No injected shift, false directions | 0 | 0 |
| No injected shift, unresolved | 49 | 29 |
| Correct full −40 m | 1,782 | 4,061 |
| Correct full +40 m | 1,831 | 4,090 |
| Correct full +40 m, only broad time bounds | 250 | 561 |

Only **1,798** histories had both fits. They came from eight recording pairs. Every shared +40 m case was already correctly signed with measured timing under both models. The 2,259 net gain came from coverage, with 2,292 additional usable histories and 33 lost. For −40 m on shared histories, Guarded gained 49 correct responses and lost none. With broader timing bounds and +40 m it gained nine and lost 39 on the shared subset despite the larger overall count. The new model does not fix unobservable report age. The change-only diagnostic returned zero correct directions on either persistent 40 m shift with either profile.

For `model_pair_decisions.csv`, the target at zero is strictly inside the band. Otherwise it is the direction of the injection. The four transition columns refer only to histories with two usable comparisons. Missing or unsupported episodes stay in the full denominator. The `change` method measures onset relative to the baseline, so persistent-shift rows illustrate the error of treating change as absolute displacement.

## Throughput

There were 13,872 common input pairs. View B produced 13,101 registered images per profile. Processing averaged 70.67 pairs/s for Silhouette and 41.29 for Guarded. The p95 service costs were 29.00 and 39.35 ms. For a modeled 30 Hz FIFO queue, **239 Guarded deliveries exceeded 100 ms**, all on one recording. The largest delay was 217 ms despite the longest individual service time being 71 ms. Silhouette had no such late deliveries. Service rates above 30 Hz averaged across recordings can hide a backlog. These costs exclude rendering, decoding and feed transport. No deadlines were applied to the position and type counts above.

## What must match

The source cohort is the 29 recorded [two-pass camera pairs](MOVING_REPLAY.md) under five weather or illumination presets. Each is a deterministic simulated path captured in separate render passes, not a pair of physical recordings. Apply the same virtual pan, tilt, roll and zoom to view B and the same background registration in both arms. View A stays fixed. Compare the bundled Silhouette detector with Guarded 811, keeping other tracking and association code unchanged.

The [driver](../airwatch/paired_models.py) hashes the input captures and their frame files before and after each paired comparison. It records the model file hashes, runtime, inference providers and selected source hashes in the local manifest. Process source folders in a deterministic order based on their names, alternating which model runs first. This reduces systematic order effects but cannot guarantee identical machine load. Execute one model at a time. The two camera workers inside a model still operate concurrently.

A paired record needs both runs to finish, an identical camera description, identical slot sequence and identical registration availability. A mismatch stops publication of that pair. Completed runs retain input and output digests. Repeating the identical command checks existing pairs and resumes at the next unfinished pair. A changed model, configuration, implementation or input requires a new destination. The image files and model weights stay outside the public repository.

## Comparison rules

- Evaluate both profiles on the same scheduled epochs. Count missing estimates and abstentions. Report changes on the intersection of supported samples separately from the change in coverage.
- For type, compare both-correct, gained, lost and both-wrong counts where both issued labels. Preserve cases with a label from only one profile. A method that withholds more calls can look better among its released labels.
- Compare optical position, height and along-speed errors against the same synthetic truth. Evaluate the seven [timing strategies](PERSISTENT_GAP.md) including the [clock veto](ABSOLUTE_CLOCK.md), with unchanged interventions. Pair by input, draw, method, onset and shift. Check input perturbations and delivery flags before comparing decisions.
- Keep measured service time and simulated FIFO delay separate. The position and discrepancy tables are computed at exposure times. Decode, rendering, model startup, display and feed transport are outside these service measurements. A replay throughput measurement cannot establish end-to-end live capacity.

## Running the study

Use existing local source pairs and both sets of model files. Supply a fresh destination and a writable local results directory. An optional `--until` timestamp needs an explicit UTC offset. Both commands accept repeated `--stop-dir` options and check for a file named `STOP`.

```powershell
$pairs = Get-ChildItem Results/PixelPair/pair -Directory | Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.paired_models Results/MatchedModels @pairs
python -B -m airwatch.paired_store Results/MatchedModels Results/paired.sqlite
python -B -m airwatch.model_pair_report Results/paired.sqlite Results/model_pair
python -B -m airwatch.check_model_pair
python -B -m unittest airwatch.test_paired_models airwatch.test_analysis_store airwatch.test_model_pair_report
```

The [database builder](../airwatch/paired_store.py) requires every configured pair. It adds two tables to the base [analysis schema](../airwatch/analysis_store.py). `source_pairs` connects each input digest and execution order to two takes. `service` holds each slot's availability, registration time, detector times, association, total service and queue delay in seconds. The `matched_states` and `matched_decisions` views join the two methods. The baseline is Silhouette, and the candidate is Guarded 811, regardless of execution order. Report the number of independent paths and recordings along with any pooled comparison. Repeated timing draws share optical estimates and do not increase the number of independent flights.
