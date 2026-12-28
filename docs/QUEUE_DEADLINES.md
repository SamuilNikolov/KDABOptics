# Aircraft positions under a real-time deadline

**A static list of frames to skip failed when the same inputs ran a second time.** In the original Guarded replay, 239 deliveries exceeded 100 ms. A simulation that replaced the oldest waiting job skipped 13 of 13,872 input pairs and predicted zero late deliveries. We actually ran recognition again on the retained frames of all four affected takes. Substituting their newly measured service times into the same selection produced **439 late deliveries**, with a maximum lag of 582 ms. That second run held the frame selection fixed. An adaptive worker would have made new decisions as the load changed.

## Guarded results at a 100 ms deadline

| Service times and selection | Optical rule | Positions / 3,799 | Extrapolated | Along MAE | Speed MAE | Correct +40 m / 7,424 |
|---|---|---:|---:|---:|---:|---:|
| Original FIFO | Exact frame | 2,226 | 0 | 3.75 m | 1.72 m/s | 3,898 |
| Original FIFO | Allow prediction | 2,334 | 108 | 3.90 m | 1.78 m/s | 4,102 |
| Replacement, original costs | Exact frame | 2,307 | 0 | 3.83 m | 1.73 m/s | 4,090 |
| Replacement, original costs | Allow prediction | 2,334 | 27 | 3.90 m | 1.77 m/s | 4,102 |
| Same retained frames, new costs | Exact frame | 2,193 | 0 | 3.75 m | 1.68 m/s | 3,888 |
| Same retained frames, new costs | Allow prediction | 2,263 | 70 | 3.80 m | 1.74 m/s | 3,898 |

Under original FIFO service, allowing prediction recovered **204** correct +40 m directions. All 204 came from one recording. On that same recording the second cost trace left only 43 supported predictions and no usable two-window comparisons. Even a good individual position cannot supply the missing earlier or later window. Mean along-runway error also changes with which queries survive. Original FIFO prediction increased the number of supported positions with absolute along error over 20 m from 31 to 35.

Both models, six deadlines and three schedules appear in the [full table](metrics/queue_deadlines.csv). The Silhouette queue skipped no exposures. In the original Guarded backlog recording the retained inputs averaged 31.65 ms of work in the first run and 34.91 ms in the second, crossing the 33.33 ms interval between arrivals. Host load was uncontrolled. Timing changed between runs and the retained frames can change detector history. This experiment cannot separate those causes.

**No live setting changed.** The next test should choose the newest available pair at each dispatch using measured service times from that same run and repeat on matched streams in alternating order. Independent camera and radio timing remain simulated. These are repeated evaluation draws on nine simulated passages. There were no false directions on supported zero controls in these six rows. That result cannot bound field false alarms.

## Measurement rules

Use the 29 [matched camera pairs](PAIRED_MODELS.md) from KDAB. The FIFO worker runs all common exposures in sequence. A second worker simulation uses a single waiting slot. While the worker is busy the newest arrival replaces any queued pair. An arrival exactly at the release instant participates in that selection. Neither worker sees a future service cost. They both use each selected frame's original measured cost, 30 Hz arrival time and identical time origin.

For every input that would lose even one frame, the [replay](../airwatch/latest_replay.py) copies retained encoded frames without recompression and reruns both cameras, registration, detection, association, selection and optical fitting. Original exposure numbers stay intact. The queue never looks up aircraft truth, optical quality or 1 Hz decisions. Unaffected runs reuse the original inference. The third schedule, `reclocked`, uses the new costs with the frozen selection on the four rerun takes. Unchanged takes use their original timings. Replacing the original service trace with these new values could give a different keep mask, so the experiment cannot predict the exact behavior of a deployed asynchronous pipeline.

The [deadline study](../airwatch/queue_deadlines.py) scores all 131 target times per take from 1.5 to 14.5 seconds at 10 Hz. This differs from the 12 whole seconds in the main model comparison. The projection uses the most recent finished optical solution at or before the target epoch, no more than 200 ms older. The target may lack a frame. The procedure advances the source position by its fitted velocity times the elapsed **exposure** time. It keeps the original velocity and never carries over a type label. Unsupported solutions are marked by the simulator only after the choice is final.

| Rule | Maximum wait after target | Extrapolation allowed |
|---|---:|---:|
| exact | Until the exact frame finishes | No |
| wait50, wait100 | 50 or 100 ms | No |
| project0 | None | 200 ms |
| project50, project100 | 50 or 100 ms | 200 ms |

Source age is target time minus source exposure time. Queue lag is completion time minus exposure time. Processing delay never silently moves the image epoch. Missing reasons distinguish absent or skipped target exposures, work still in progress, and completed frames without a position. When extrapolation fails, the reason describes the requested epoch. A source lacking any 30 Hz input can be distinguished from a deliberately dropped input using the local frame table.

The 1 Hz study repeats the original 256 matched timing and loss draws per take. The simulated camera and report epoch errors are bounded at 20 and 50 ms respectively. The same noisy measurements, omissions and two windows are reused. A constant 40 m displacement in each direction and a zero control are compared at a 20 m threshold. The exact FIFO control must reproduce the original intervals and decisions. A successful comparison here requires adequate position support and a direction or an in-band decision as appropriate. These are conditional tests of a timestamped trajectory. The wait budgets apply to the optical side only. Render, decoding, startup, feed transport and display costs remain outside the measured service trace.

## Reproduction and data

Use the original image pairs, original model files and the verified [paired database](PAIRED_MODELS.md#running-the-study). Keep numerical library threads at one. The first two commands can use an optional UTC deadline via `--until` and repeated `--stop-dir` arguments. Supply fresh destinations.

```powershell
python -B -m airwatch.latest_replay Results/paired.sqlite Results/PixelPair/pair Results/LatestReplay
python -B -m airwatch.queue_deadlines Results/paired.sqlite Results/LatestReplay Results/queue.sqlite
python -B -m airwatch.deadline_report Results/queue.sqlite Results/queue_deadlines.csv
python -B -m airwatch.check_deadlines
python -B -m unittest airwatch.test_queue_deadlines
```

The private version 2 SQLite file records the source hash, implementation, input seeds, policy budgets and rerun digests. Join `runs` to `frames` by take and queue. A null completion means the worker skipped that input. Join `queries` by take, queue, policy and tick for the source epoch, age, reason and signed along, vertical and speed errors. Join `comparisons` by take, queue, policy and draw for early and late counts, control interval and the three outcomes. Pair with the original source database using its digest, take ID and tick or draw. The draw key alone is never a new flight identifier.

The [public summary](metrics/queue_deadlines.csv) gives counts relative to the matching FIFO policy. `replayed` selects takes losing at least one frame under replacement. `backlog` selects takes with any original lag above 100 ms. Both subsets overlap the pooled totals. Percentiles use nearest rank. Error means include supported query times only. Report coverage beside errors because policies return different sets of positions. Conditional timing draws share imagery, trajectories and seeds across scenarios. They cannot be counted as independent aircraft.
