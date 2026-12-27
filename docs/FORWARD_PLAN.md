# Final velocity comparison plan

[Final results and confirmation subset](FORWARD_FINAL.md) · The comparison was fixed in commit `ed6ad45` before the confirmation batches.

Recorded at 07:39 UTC on 27 December 2026. The last completed batch observed before recording this plan was 22,305. The experiment is bounded by 08:36:41 UTC.

Use all complete blocks of 18 batches for an exploratory summary. Separately evaluate batches from index **23,040 inclusive** through the last complete block. If fewer than two such blocks finish, omit the replication. The new timings reuse the same ten synthetic camera views. They do not test transfer to new footage.

The primary comparison at 3.5 simulated seconds after the initial response uses the [frozen cautious policy](VELOCITY_BIAS.md) against the raw estimate and the always-combined estimate. Pool all six sizes and three timing offsets. Report the persistent 1–3 m/s velocity bias, onset of an API delay and growing velocity bias separately. A gain on one condition does not establish a gain on the others. All other horizons, methods, slices and conditions are exploratory.

Use the existing [scoring rule](../airwatch/forward_report.py) and [fixed coefficients](metrics/velocity/gate.json). Count both shifted directions in the denominator, including misses. A success requires a quiet paired control, a linked and timely initial response with the correct direction, and a same-direction estimate within 5 m. Count unshifted responses separately. Report absolute error on eligible responses only. Estimate the standard error of paired percentage-point differences across complete blocks. The timing, matching and decision stages remain frozen. None of these distance corrections can suppress a false initial response.

## Aggregation

After the worker finishes, use the local folder containing the checksummed outcome archives. This command determines the end of the last complete block and writes only aggregated values to a fresh output path.

```powershell
$d = "Results/Recognition/weather/Forward10"
$stop = python -c "from pathlib import Path; from airwatch.forward_summary import completed; print(completed(Path(r'$d'))[1])"
python -m airwatch.forward_summary "$d" "$d/forward_final.csv" --stop $stop
python -m unittest airwatch.test_forward_summary airwatch.test_forward_report airwatch.test_speed_gate
```

The summary reads the original files in order, verifies the experiment manifest and checksum of each included batch, and groups the 18 batches in each complete block by size. Each size occurs at three onset offsets. The same scorer computes every method on the same examples. A partial final block is excluded. The run script never modifies existing checkpoints.

For each method, `pp` and `se_pp` are the paired change from raw and its standard error in percentage points. The corresponding `combined_pp` and `combined_se_pp` columns use the always-combined estimate as the reference. The denominator includes all shifted histories. Control counts belong to the underlying detector, so they repeat across distance estimators. Mean errors use the eligible subset and include estimates that changed sign. The two horizons are paired measurements on the same histories.

For a reproducibility check, the vectorized summary was compared with the original implementation on the first 108 saved batches and on the last 54 batches of that prefix. It reproduced counts, gains and standard errors on every row. The order of floating-point addition can change the last decimal of a mean rounded to four places. These checks use early batches, separate from the confirmation window.

## Verify an aggregate table without Unreal

With Python 3 and the public CSV, run `python airwatch/forward_check.py path/to/forward_final.csv`. The standalone reader checks the full set of conditions, sizes, horizons and methods. It verifies denominators, paired count changes, effect sizes and weighted errors. It prints the three planned conditions for each range. It cannot reconstruct the camera links or the variation across blocks from the public aggregates.

To draw the confirmation chart with Pillow installed, use `python -m airwatch.forward_figure path/to/forward_final.csv comparison.png`. Use a fresh output path. The optional `--exploratory` flag selects the whole run.
