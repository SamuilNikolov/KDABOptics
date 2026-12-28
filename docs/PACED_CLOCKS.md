# Which timestamp belongs on an optical position?

**Keep the exposure timestamp with the measurement.** On a deliberately overloaded FIFO replay, assigning the time recognition finished to an older image produced an apparent displacement in all 1,269 usable zero-shift histories. Using the exposure time produced zero false directions on the identical histories. The median absolute midpoint error went from 3.54 m to 111.85 m. These are repeated testbed draws from only **two passages** with usable comparisons.

[All 54 timing groups](metrics/paced_clocks.csv) · [Paced replay design and costs](PACED_DISPATCH.md) · [Timing experiment](../airwatch/paced_clocks.py)

A [follow-up with simulated independent marks](FRAME_WITNESS.md) tests whether missing exposure timestamps can be recovered from nearby timing observations and what happens if the reference shares a clock error.

## Mechanism

For each fixed image and report pair, take reported station minus optical station, then add optical forward speed times the estimated interval from report position time to image exposure. All positions use the same signed runway axis. A frame tagged 600 ms too late on a 60 m/s pass adds a spurious 36 m in this linear correction. That exceeds the 20 m direction threshold even if the original positions agreed.

The schedule uses three time markers. **Exposure** is the simulated time associated with the original image. **Dispatch** is when processing starts. **Completion** is when the optical result is ready. Only the time marker changes between comparisons. Associations, exposures, position estimates, receipt times, loss masks, the 1 Hz perturbations and scoring windows are identical. The two wrong markers deliberately ignore queue or service time while retaining the original ±70 ms combined clock allowance. These are counterfactual implementation errors. The current replay stores the markers separately.

## A severe backlog

The first comparison waits for the exact requested image with no limit. FIFO produced 1,269 usable histories of 3,072 scheduled. For the usable late packets, image age on completion reached 5.09 s on the crossing and 3.03 s on the climb. Dispatch time already contained most of the delay.

| Camera tag | False directions at zero | Correct −40 m | Correct +40 m | Median absolute midpoint error |
|---|---:|---:|---:|---:|
| Exposure | 0 | 1,269 | 1,269 | 3.54 m |
| Dispatch | 1,269 | 0 | 1,269 | 109.96 m |
| Completion | 1,269 | 0 | 1,269 | 111.85 m |

A test with only a forward displacement would have shown perfect directional performance among usable histories for every camera tag. The control and backward cases reveal the failure. With a 100 ms deadline, this FIFO replay produced **zero** usable comparisons. An empty comparison set cannot establish a low false-alert rate.

## Short queues under the 100 ms deadline

| Worker and camera tag | Usable / 3,072 | False directions at zero | Correct −40 m | Correct +40 m | Median absolute midpoint error |
|---|---:|---:|---:|---:|---:|
| Latest, exposure | 906 | 0 | 904 | 906 | 3.47 m |
| Latest, completion | 906 | 0 | 884 | 906 | 6.37 m |
| Stride20, exposure | 1,051 | 0 | 1,049 | 1,051 | 3.21 m |
| Stride20, completion | 1,051 | 0 | 1,035 | 1,051 | 5.09 m |

Completion timing lost 20 backward successes under Latest and 14 under Stride20. In these groups the loss was an unresolved interval with no reversed directions. The 100 ms deadline removes late responses but leaves smaller timing biases. Keep the camera exposure, clock domain and uncertainty separate from the worker's processing timestamps. If the exposure clock cannot be independently verified, the measured computing lag alone cannot establish a valid discrepancy. See [independent clock requirements](ABSOLUTE_CLOCK.md).

## When could a decision be made?

The two-window test needs three reports in each window. It checks the three-, four- and five-report prefixes of the second window after applying losses and optical availability. Each report is available at its simulated snapshot time. The corresponding optical input becomes usable only after processing finishes. Use the later of those two times and retain the first eligible prefix, its outcome, the first directional outcome and the final decision separately.

Measure delay from the **first scheduled snapshot in the second window**, even when that packet is lost. Under the 100 ms budget, the median time to eligibility among usable histories was 2.47 s for Latest and 2.34 s for Stride20. With exposure timestamps, 587 and 763 of 3,072 histories respectively gave a correct first direction within three seconds on +40 m. Unlimited FIFO took a median of 5.75 s to eligibility. No FIFO history gave a correct +40 m direction within three seconds. These times exclude additional network transit and are relative to the test window. The onset of a real event would be unknown.

## Reproduction and limitations

The [paced database](PACED_DISPATCH.md#reproduction) retains signed optical errors, so the offline audit first reconstructs the along-axis observation from each error and its reference. It verifies every original exposure interval within one micrometre and all three original classifications before scoring other clocks. Timing perturbations use the same camera bias and report-age errors as the paired experiment. A full-history optical support failure would withhold the trial from scored decisions. None of these histories had an unsupported outcome. The assumed pairing of images to reports is held fixed to isolate the timing step. Re-associating tracks under a wrong clock could fail differently.

```powershell
python -B -m airwatch.paced_clocks Results/paced.sqlite Results/paced-clocks.sqlite Results/paced_clocks.csv
python -B -m airwatch.check_paced
python -B -m unittest airwatch.test_paced_clocks
```

The local version 1 output contains 184,320 packet rows and 165,888 decision rows. Join by run, policy and draw with packet index or clock and shift as appropriate. It stores the source digest, timestamps in seconds, seed references, status, residual in metres, optical speed in metres per second, elapsed-time interval, final bounds and decision times. The [public checker](../airwatch/check_paced.py) reconciles all 216 worker, paired and timing summaries. The four selected stress views, repeated schedules and simulated timing draws do not provide a field false-alarm estimate or evidence of real interference.
