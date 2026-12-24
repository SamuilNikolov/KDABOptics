# Separate the clock change from the displacement

Run `python -m airwatch.gateway_demo` with the [Airwatch environment](RECOGNITION.md). This self-contained example uses analytic 30 Hz bearings and 1 Hz reports. At 40 m/s a half-second age increase and a 20 m backward shift produce identical target observations. An age increase plus a 20 m forward shift also produces exactly the same observations as an unchanged target. The demo checks equality of the full input sequences and abstains on direction. In the last two examples a forward 50 m shift occurs two seconds before or after the timing change. The comparator identifies the forward direction in both.

[Previous assumption and bounds](GATEWAY_BOUNDS.md) · [Exploratory comparison](metrics/latency936/async16.csv) · [Held-out timing comparison](metrics/latency936/strict24.csv)

## What changed

The common clock change can now occur at a different report than the target's displacement. For every clock split consistent with the peer estimate, try every supported displacement split in the target history. An observed shortfall is modeled as speed times a delay at the first split, minus the displacement at the second. Profile out displacement by weighted least squares. The remaining loss is quadratic in lag. When the two splits coincide the columns are proportional and every lag has the same best-fit loss.

For unknown target participation, allow the interval between zero and the peer lag including its uncertainty. Retain every pair of splits and lag range within the chosen squared margin of the best fit. Bound the displacement over these alternatives and report a direction only when the envelope excludes zero. Camera corroboration requires a linked signed change greater than 2 m across all retained splits and lags. The optical check uses a change of means over the nearest two or three valid reports on either side, corrected for projected speed. It differs from the median used in the earlier comparator. These are model envelopes without a calibrated coverage guarantee.

## Matched results at ±25 m

The first run on 16 histories (670000–670015) improved estimates for events two seconds apart but produced extra false alerts. We added a conservative 3.75 margin alongside the original 2.58, then tested both on 24 new timing histories (680000–680023) with the same 20 simulated camera recordings. The table shows camera-backed estimates within 5 m per **960** shifted opportunities. The target shares the full peer delay in the first three rows. Each row is a different experiment and some controls are identical.

| Scenario | Same split | Separate splits | Conservative separate splits |
|---|---:|---:|---:|
| Shift 2 s earlier | 10 | 148 | 112 |
| Simultaneous | 18 | 39 | 30 |
| Shift 2 s later | 4 | 115 | 75 |
| Half of peer delay | 52 | 68 | 36 |
| No target delay | 34 | 23 | 7 |
| Delay recovery | 24 | 40 | 20 |

The conservative method improved earlier shifts from 1.0% to 11.7% and later shifts from 0.4% to 7.8%. Most scheduled shifts still lack a precise image-backed estimate. When the shift came earlier, motion alone gave 256 conservative estimates within 5 m. Requiring camera agreement reduced this to 112.

| Camera false alerts per 480 zero-shift controls | Same split | Separate splits | Conservative separate splits |
|---|---:|---:|---:|
| Full delay increase | 0 | 3 | 0 |
| Half delay increase | 0 | 0 | 0 |
| Peers alone delayed | 0 | 0 | 0 |
| Delay recovery | 0 | 9 | 3 |

Each delay increase had a time classification on 280 of 480 reference panels. The remaining panels could not yield an estimate. The decision uses two seconds of additional target history after the first linked peer time decision, capped at the end of the 16 s clip. Counts include every miss. Earlier, simultaneous and later changes use the same zero-shift controls. The target never contributes to the reference estimate. These results are conditional on synthetic groups of separate tapes aligned in time. Real simultaneous coverage and receiver latency remain unmeasured.

## Reproduction

The demo and unit tests require no local flight recordings. To reproduce the two comparisons with the existing Cadence836 cache, choose unused output names.

```sh
python -m unittest airwatch.test_gateway_async airwatch.test_gateway_tables
python -m airwatch.gateway_bound_trials Results/Recognition/weather/Cadence836 async16.csv --first 670000 --count 16 --compare
python -m airwatch.gateway_bound_trials Results/Recognition/weather/Cadence836 strict24.csv --first 680000 --count 24 --strict
```

The table uses `rule=image` with `unknown`, `async_unknown` and `strict_unknown`. Sum the shifted cases over both signs, count false controls once. The other policies illustrate the effect of assuming shared or independent timing.
