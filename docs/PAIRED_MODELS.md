# Matched recognition replay protocol

The [first analysis dataset](ANALYSIS_DATA.md) has two profiles on different takes. This follow-up uses the **same source frames** twice. The comparison is in progress. Counts from a partial replay are excluded from the published results.

## What must match

The source cohort is the 29 recorded [two-pass camera pairs](MOVING_REPLAY.md) under five weather or illumination presets. Each is a deterministic simulated path captured in separate render passes, not a pair of physical recordings. Apply the same virtual pan, tilt, roll and zoom to view B and the same background registration in both arms. View A stays fixed. Compare the bundled Silhouette detector with Guarded 811, keeping other tracking and association code unchanged.

The [driver](../airwatch/paired_models.py) hashes the input captures and their frame files before and after each paired comparison. It records the model file hashes, runtime, inference providers and selected source hashes in the local manifest. Process source folders in a deterministic order based on their names, alternating which model runs first. This reduces systematic order effects but cannot guarantee identical machine load. Execute one model at a time. The two camera workers inside a model still operate concurrently.

A paired record needs both runs to finish, an identical camera description, identical slot sequence and identical registration availability. A mismatch stops publication of that pair. Completed runs retain input and output digests. Repeating the identical command checks existing pairs and resumes at the next unfinished pair. A changed model, configuration, implementation or input requires a new destination. The image files and model weights stay outside the public repository.

## Planned comparisons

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
python -B -m unittest airwatch.test_paired_models airwatch.test_analysis_store
```

The [database builder](../airwatch/paired_store.py) requires every configured pair. It adds two tables to the base [analysis schema](../airwatch/analysis_store.py). `source_pairs` connects each input digest and execution order to two takes. `service` holds each slot's availability, registration time, detector times, association, total service and queue delay in seconds. The `matched_states` and `matched_decisions` views join the two methods. The baseline is Silhouette, and the candidate is Guarded 811, regardless of execution order. Report the number of independent paths and recordings along with any pooled comparison. Repeated timing draws share optical estimates and do not increase the number of independent flights.
