# Aligning measured exposures without an aircraft report

The research receiver compares an optical exposure and a **state measurement**. A packet arrival time, movie frame index or nominal frame rate cannot establish that relationship. This offline tool maps a phone's measured exposure times to an independently observed reference clock. It uses no aircraft motion or ADS-B positions. It cannot recover timing metadata omitted by the capture device.

## Example

From the repository root, run this check using Python alone. Both files are synthetic.

```sh
python -m airwatch.align_exposures --marks docs/examples/synthetic_marks.csv --exposures docs/examples/synthetic_exposures.csv --jitter-ms 1.5 --budget-ms 25
```

The [six exposures](examples/synthetic_exposures.csv) include a longer gap. The [marks](examples/synthetic_marks.csv) yield a rate of +35 parts per million, an absolute error bound of about 6.50 ms and a change bound of 5.02 ms under the specified assumptions. Add `--output Results/PhoneTiming` with a fresh destination to save `timing.json` and the aligned `exposures.csv` for the [video reader](PHONE_PILOT.md#3--replay-with-the-correct-timebase). Failed checks or exceeded budgets return exit status 2 and leave the destination absent. Invalid data stop the command.

## Collect independent marks

1. Preserve an exposure midpoint time in seconds from the same camera clock for every decoded frame. Preserve variable gaps. Select the frame reference row for rolling readout and bound the extra timing variation at other rows. Check whether stabilization or processing changes the recorded times.
2. Record physical reference events visible to the camera and timed independently on the common clock. Use the same clock basis as the decoded report timestamps. One option is a local timed indicator whose actual light transitions are logged by an independent sensor. A software request to switch it on does not measure the transition time.
3. For each event, supply a camera time and lower and upper reference times consistent with that camera time. Include ambiguity due to integration duration, sampling, readout and uncertainty in the event time. Use seconds throughout. Reserve separate events as checks before fitting. Give fit marks at or beyond both ends of the analyzed video. Crop the analyzed segment if necessary and reindex the corresponding frames in presentation order.
4. Provide 2–64 distinct fit marks and at least two independent checks inside the video. Spread checks across the recording. Set a measured per-frame timing allowance in `--jitter-ms` and an explicit camera-side budget in `--budget-ms`. The example values are illustrative. Do not relax limits after seeing aircraft residuals.
5. Treat each restart, clock step or unexplained rate change as a new segment. Verify the reference clock and the report state times separately. No allowance for the report source is included here.

## What the bounds cover

The model is reference time = rate × camera time + offset. Each mark defines a strip of permissible affine maps. For two ordered camera times x and y with respective intervals [a,b] and [c,d], the allowed rates range from (c − b)/(y − x) to (d − a)/(y − x). The intersection across every fit pair must have a strictly positive minimum. The exported map uses the midpoint of this intersection and the midpoint of its feasible offset interval. The checks play no part in choosing this map. Every check must contain the exported prediction.

The absolute bound uses the largest departure from the exported map at either end of the recording, across all feasible maps. The change bound uses the maximum rate deviation times duration because the offset cancels when taking a difference. Both include the declared per-frame allowance and timestamp rounding, twice for a difference. These are conditional geometric limits. They assume one affine clock and valid input intervals. Even several successful checks can miss an excursion between marks. The bounds do not account for incorrect camera time definitions or unmeasured nonlinear drift.

## Synthetic 20-minute check

The [reproducible test](../airwatch/test_align_exposures.py) covers 36,001 timestamps including both endpoints, sampled at 30 Hz. A linear clock runs 35 ppm off the reference. Fit marks occur at 0, 600 and 1,200 s with separate checks at 300 and 900 s. All event windows are centered on the generated mapping. The per-frame allowance is 1.5 ms. The example budget is 25 ms for both quantities.

| Mark half-width | Absolute bound | Change bound | Export |
|---:|---:|---:|---|
| 1 ms | 2.50 ms | 5.00 ms | Yes |
| 5 ms | 6.50 ms | 13.00 ms | Yes |
| 10 ms | 11.50 ms | 23.00 ms | Yes |
| 17 ms | 18.50 ms | 37.00 ms | Withheld |

Moving the two independent checks by opposite 30 ms offsets with 5 ms half-widths caused both to fail by 25 ms. The fit still returned +35 ppm. This demonstrates the value of independent checks. It supplies no measurements of an actual phone. See [paired timing sensitivity](AGE_BUDGET.md) for why a 25 ms allowance can still cost precision.

Run `python -m unittest airwatch.test_align_exposures` to repeat the checks.
