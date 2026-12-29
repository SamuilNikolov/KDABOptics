# How much does an independent position timestamp help?

The [follow-up on changing age](AGE_BREAK.md) tests hidden delays which appear or disappear between independent readings.

**In the KDAB simulation a second timestamp tied to the actual source position recovered 6,238 forward 25 m shifts out of 7,812 comparisons, even with half a second of hidden delay.** An equally precise timestamp tied to the same stale source recovered zero. It produced 2,100 false backward calls on unshifted histories. This is a test of hypothetical metadata quality. The real clips do not supply this independent timing channel.

[Matched results](metrics/epoch_witness.csv) · [Previous hidden-age test](FRESHNESS_ANCHOR.md) · [Interval estimator](../airwatch/source_window.py)

## Preserve the camera and change only the timing information

Use the 4 m optical correction and 1 Hz histories from the previous experiment. A history requires at least three usable position comparisons in both the original early and late windows. Assess the last five report opportunities at the end of the late window. A separate simulated source supplies a reading of position age with independent uniform error. Each reading is attached to the corresponding report. The decision sees measured ages, exposure offsets and their assumed bounds. No aircraft type, injected delay or true epoch enters the estimator.

| Source of late position time | Supported | False backward / forward | Unresolved | Correct −25 / +25 m | Midpoint MAE | Mean width |
|---|---:|---:|---:|---:|---:|---:|
| Original paired tags | 7,812 | 2,092 / 0 | 2,753 | 7,812 / 0 | 21.54 m | 6.23 m |
| Independent within 50 ms | 7,812 | 0 / 0 | 19 | 5,428 / 6,238 | 2.71 m | 6.23 m |
| Independent within 150 ms | 7,812 | 0 / 0 | 425 | 2,117 / 2,912 | 3.26 m | 15.12 m |
| Same stale epoch with separate noise | 7,812 | 2,100 / 0 | 2,693 | 7,812 / 0 | 21.56 m | 6.24 m |
| Independent reading biased 200 ms high | 7,812 | 0 / 91 | 1,065 | 251 / 7,807 | 9.62 m | 6.23 m |

All five late positions were an extra 500 ms old. The original row comes from [the paired control](metrics/freshness_anchor.csv). The others use at least three tagged observations. The biased case still declares a 50 ms bound. The camera exposure bound stays at 20 ms. The threshold is 20 m, and intervals describe timing uncertainty only. Zero false calls in the sample cannot establish safety or attribution to spoofing.

## What happens when tags go missing

Given an independent reading, subtract the primary age to bound any additional delay. Include both clocks' stated uncertainties. A constant extra delay in [0, 1] seconds must lie in the intersection of these bounds. The clock test uses no position residuals. If every late source tag is missing, the clock data say nothing beyond the assumed range.

| 40% of independent tags randomly hidden | Supported | Unresolved at zero | Correct −25 / +25 m | Conditional MAE |
|---|---:|---:|---:|---:|
| Use at least three tagged reports | 4,047 | 12 | 2,811 / 3,207 | 2.70 m |
| Reserve up to 1 s on missing tags | 7,812 | 1,837 | 2,562 / 3,077 | 2.64 m |
| Fill from at least one tag under constant delay | 7,598 | 84 | 4,227 / 5,025 | 2.77 m |
| Fill from at least two under constant delay | 6,438 | 40 | 3,849 / 4,487 | 2.68 m |

The same 500 ms condition applies throughout. No rule gave a false direction on these controls. Among the 4,047 histories all four could score, the tagged-only rule recovered 2,811 / 3,207 directions at ±25 m. Both constant rules recovered 2,604 / 2,979. Their larger total counts reflect additional coverage.

**The constant rule failed when the delay changed during an outage.** Keep independent readings only for the first two late opportunities, then add 500 ms age for the last three. The one-tag rule produced 798 false backward calls on 7,718 supported histories. Requiring two still gave 504 on 5,840. The conservative reserve gave zero, with 4,152 unresolved. If all tags are present, a constant-delay check rejects 7,718 histories in this condition even though the tagged-only rule recovers 5,403 / 6,260 directions and has zero false calls. A change in delay is evidence against that particular assumption. No live policy changed.

## Data, units and reproduction

```powershell
python -B -m airwatch.epoch_witness Results/bounded.sqlite Results/freshness.sqlite Results/epoch.sqlite
python -B -m airwatch.epoch_summary Results/epoch.sqlite Results/epoch_witness.csv
python -B -m airwatch.check_epoch_witness
python -B -m unittest airwatch.test_epoch_witness
```

Use the [previous local archives](FRESHNESS_ANCHOR.md#reuse-and-verification) and new output names. The code checks input digests, nominal controls, the four sustained-delay paired and reserve intervals and all eligibility masks. An independent SQL tally verified 336 full-population count summaries. Preserve model and acquisition metadata through the version 1 lineage and recording IDs. No individual histories or clips are published.

- The store includes all 28,160 detector-history schedules and 140,800 late opportunities, including missing packets and unsupported states. The `samples` table contains snapshot time, camera tick, packet retention, active mask, speed, unshifted position residual, exposure offset, simulated age, primary reading, standardized jitter and dropout draw. The three `age*_m` fields are signed changes of station in metres from looking up the earlier trajectory. The source reading generator uses seed 293771 with the image source digest, sharing noise and dropout across both detectors, interventions and policies.
- Each eligible history links by recording ID and draw to the `results` table. The 1,957,872 rows cross six latency patterns, seven tag conditions and four rules. `runs` decodes the run number. Status 0 means supported, 1 too few tags and 2 inconsistent timing. Missing intervals remain null. `offset_min_s` and `offset_max_s` are the proposed constant-delay bounds in seconds. Empty intersections indicate conflict. Endpoints of displacement are in metres.
- The population `all` uses 7,812 Guarded or 3,842 Silhouette histories, each of 14,080 scheduled. `both` uses the 3,729 common detector histories. `common` restricts each tag and delay condition to histories supported by all four timing policies for that detector. Empty sets carry counts with blank errors. Populations overlap. These are nine simulated passages from five seeds with repeated draws.
- `positive_min` counts selected windows with a strictly positive lower bound and no conflict. `clock_conflict` counts incompatible constant-offset bounds, even under policies which ignore that assumption. Both describe clock consistency and cannot identify malicious activity. `change500` and `change1000` start at the third of five late packets. `cut` removes tags for those final three, while `sparse` hides each with probability 0.40. All clocks and ages in this study are simulated.
