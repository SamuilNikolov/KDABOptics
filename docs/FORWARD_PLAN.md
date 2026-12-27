# Final velocity comparison plan

Recorded at 07:39 UTC on 27 December 2026. The last completed batch observed before recording this plan was 22,305. The experiment is bounded by 08:36:41 UTC.

Use all complete blocks of 18 batches for an exploratory summary. Separately evaluate batches from index **23,040 inclusive** through the last complete block. If fewer than two such blocks finish, omit the replication. The new timings reuse the same ten synthetic camera views. They do not test transfer to new footage.

The primary comparison at 3.5 simulated seconds after the initial response uses the [frozen cautious policy](VELOCITY_BIAS.md) against the raw estimate and the always-combined estimate. Pool all six sizes and three timing offsets. Report the persistent 1–3 m/s velocity bias, onset of an API delay and growing velocity bias separately. A gain on one condition does not establish a gain on the others. All other horizons, methods, slices and conditions are exploratory.

Use the existing [scoring rule](../airwatch/forward_report.py) and [fixed coefficients](metrics/velocity/gate.json). Count both shifted directions in the denominator, including misses. A success requires a quiet paired control, a linked and timely initial response with the correct direction, and a same-direction estimate within 5 m. Count unshifted responses separately. Report absolute error on eligible responses only. Estimate the standard error of paired percentage-point differences across complete blocks. The timing, matching and decision stages remain frozen. None of these distance corrections can suppress a false initial response.
