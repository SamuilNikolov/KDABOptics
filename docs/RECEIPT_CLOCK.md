# What can the cameras say when a 1 Hz report arrives?

**A better position estimate cannot resolve an unknown timestamp by itself.** With reliable primary timing, the 4 m optical correction lowered displacement error from 3.94 to 2.94 m. With an extra 500 ms of unreported age, the same correction increased false backward calls from 353 to 530 of 2,832 eligible histories. The earlier positive optical bias had partially cancelled the negative timing error.

[Coverage and failed joins](metrics/receipt_coverage.csv) · [Timing and displacement](metrics/receipt_decisions.csv) · [By sky and passage](metrics/receipt_groups.csv) · [Time matching](../airwatch/receipt_clock.py) · [Experiment](../airwatch/receipt_study.py)

## Anchor the deadline to packet receipt

The [paced stereo replay](PACED_STEREO.md) measured when group outputs became available relative to the exposure. Its analysis tested a deadline for a given camera epoch. Here, the receiver starts a separate deadline at each simulated radio receipt. The original randomized query indices no longer select the comparison image.

Use a 10 Hz optical state stream from both [original and corrected image points](ROTATING_ANCHOR.md). Match the latest completed query whose **recorded** exposure time is at or before receipt and within 200 ms. A completed failed fit stays a failure. An absent exposure has no completion. Never choose a frame by aircraft identity, displacement, or simulated truth. The replay uses the exact measured completion times in a common local clock. Camera exposure timestamps have an independent constant error drawn within ±20 ms for each history.

| In-flight pairs | Receiver wait | Used packets / 38,400 | Mean recorded age | Eligible histories / 3,840 |
|---|---|---:|---:|---:|
| One | None | 24,891 | 101.2 ms | 2,794 |
| One | 50 ms | 25,109 | 51.4 ms | 2,832 |
| One | 100 ms | 25,220 | 49.7 ms | 2,845 |
| Two | None | 24,895 | 101.2 ms | 2,779 |
| Two | 50 ms | 25,197 | 52.8 ms | 2,838 |
| Two | 100 ms | 25,220 | 49.6 ms | 2,845 |

At one pair and 50 ms, 5,877 opportunities were lost to packet loss, 111 had no recent completed camera exposure, and 7,303 lacked a fit. Of the 25,109 used comparisons, 12,532 finished after receipt but within the allowed wait. Both position methods used the same packets here. The clock traces include detection and stereo grouping. Applying a different point calibration, joining packets and calculating the interval were offline operations, so these budgets are optimistic for an integrated service.

## Separate position age from availability

The following results use one pair and a 50 ms receiver deadline with the 4 m correction. Each of the last five reports carries up to 800 ms of jitter plus an undisclosed half-second delay. The simulated primary timestamp remains tied to the original epoch. The simulated independent timestamp has up to 50 ms error relative to the actual position epoch. The shared version has independent noise but repeats the wrong epoch.

| Timing evidence | False directions at zero | Unresolved at zero | New −25 m / +25 m calls | Mean width | Midpoint MAE |
|---|---:|---:|---:|---:|---:|
| Primary only | 530 | 1,054 | 2,302 / 0 | 5.81 m | 19.25 m |
| Second tag shares stale epoch | 533 | 1,033 | 2,299 / 0 | 5.81 m | 19.24 m |
| Independent on all packets | 0 | 15 | 1,920 / 2,399 | 5.80 m | 3.19 m |
| Independent, 40% randomly missing | 0 | 628 | 942 / 1,220 | 20.62 m | 3.09 m |
| Prefer three independent tags | 0 | 622 | 1,103 / 1,396 | 19.28 m | 3.16 m |
| Reserve a full second on every report | 0 | 2,148 | 0 / 0 | 47.27 m | 3.13 m |

All rows have 2,832 eligible histories. A new directional call excludes a case that already fired in that direction without displacement. For example, primary-only timing gave a backward call on **all** 2,832 negative injections, but 530 had already fired on the unshifted controls. The published `from_inside_` counts further require the control interval to lie completely inside ±20 m. A low midpoint error can coexist with an interval too wide to decide anything.

For missing independent tags, permit 0–1 s of additional age on each missing packet separately. The preference rule uses only independently tagged positions when three or more are available. Otherwise it uses all eligible reports with those separate reserves. No extrapolation of hidden age across an outage is assumed.

## Failure cases and uncertainty

The [sparse timestamp experiment](SPARSE_EPOCHS.md) compares two-tag agreement to averaging, including outages, one faulty reading and an incorrect shared clock.

* At 500 ms hidden age, the raised A320neo arrival produced a false backward call in all 224 eligible histories under primary timing. The crossing contributed 270 of 632. Even with independent timing the crossing had 7.10 m midpoint error and detected only 81 of 632 backward shifts, versus 598 forward.
* With one full second of unreported age, primary timing produced 2,803 false directions. When 500 ms appeared on the third late report, it produced 291. When the second and third late reports alone were one second older, it produced 389. Independent simulated readings on every report produced zero in each of those three tests. This cannot establish a field false alarm rate.
* There were 2,766 histories eligible in all 12 combinations of position method, queue and deadline. With independent timing and 500 ms hidden age, the 4 m correction gave 3.15 m midpoint MAE immediately and 3.14 m at 100 ms with one pair. Timing evidence mattered more than waiting for another frame in this comparison.
* Fifteen recordings reuse five passages across three skies. Each has 256 repeated histories. The 1 Hz reports, their loss and their timestamp errors are simulated. The real recordings provide no independent position timestamps for this experiment. A discrepancy alone cannot establish spoofing or jamming.

## Estimator and audit

At each packet subtract optical station from reported station. Add optical speed along the runway times the bounded difference between exposure and source epoch. Independent clocks give a combined 70 ms uncertainty in either direction. For each five-packet window require at least three usable observations, with optical speed at least 8 m/s. Require both early and late windows. Classify using the late median lower and upper endpoints. The 20 m test requires the entire interval to pass the threshold. The receipt wait applies per packet. Final classification uses the complete late window.

The timing intervals bound modeled clock error only. With an undisclosed delay the primary clock assumption is deliberately violated. Radio noise, optical position bias, motion curvature and association errors remain. Additional checks independently selected the latest completed query on 9,000 packet opportunities and reproduced 1,998 evaluated intervals plus 702 missing results for three half-second timing treatments.

```powershell
python -B -m airwatch.receipt_study Results/rotating.sqlite Results/paced.sqlite Results/receipt.sqlite
python -B -m airwatch.receipt_report Results/receipt.sqlite Results/receipt-summary
python -B -m unittest airwatch.test_receipt_clock
```

The private database contains 38,400 input opportunities, 230,400 timestamp joins, 460,800 optical packet outcomes, 46,080 histories and 1,382,400 timing estimates including missing results. Join via take, draw and packet index, then path for queue and budget, variant for optical method and arm for the timing treatment. Slots and randomization are shared across alternatives. The `observations` and `verdicts` views preserve the keys. Times are seconds unless marked ms. Station and interval bounds are metres. Speed is metres per second. Keep the provenance, media, fitted parameters and row-level archives local.
