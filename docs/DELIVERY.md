# Evaluating measurement time and delivery time separately

An image exposed at 12.0 s might reach the comparator before the associated position packet. Rejecting the packet immediately can leave too little evidence to compare. Holding both inputs for a longer interval can cost enough time to miss a short response deadline. This study varies that wait while replaying exactly the same optical measurements and simulated position reports.

## Protocol

The [24 development camera recordings](REPORT_STEPS.md) cover heavy rain, lighter rain and squall scenes. Each clip supplies 16 s of existing optical output. The same 5 Hz jittered measurement schedule and report error draws from six cadence-study repeats are used under all delivery profiles. The position change begins seven seconds into the clip and lasts nine seconds. Cases are unchanged noisy positions, positions taken from 200 ms earlier, 10 or 25 m lateral displacement and 10 m vertical displacement. Signs alternate by seed. A transport delay leaves the measurement timestamp intact. The 200 ms case changes the position associated with a timestamp, even if transport is perfect.

The [arrival event generator](../airwatch/delivery_replay.py) uses synthetic delays. These are experiment settings without measurements of a physical receiver, phone or network.

| Profile | Position delay | Optical delay |
|---|---|---|
| Prompt | 25 ms lognormal median, log standard deviation 0.25 | 18 ms median, log standard deviation 0.2 |
| Bursty | 115 ms median, log standard deviation 0.5, plus 250 ms on 7% of packets in expectation | Same base as prompt, plus 95 ms on 5% of exposures in expectation |
| Slow | 360 ms median, same scatter and spikes as bursty | Same as bursty |

Delays are capped at three seconds. An input is discarded if it arrives after its own deadline. Five wait settings are tested, 65, 150, 250, 500 and 800 ms. Deadlines are checked at every input arrival and every 10 ms timer tick, through the last deadline. Packets and frames remain ordered by their original measurement timestamps when released. The optical association tolerance remains 65 ms in every setting. Reordering counts include accepted arrivals older than a previously accepted measurement of the same stream. The [local input adapter](INTEGRITY.md) also handles conflicting packets and queue overflow. This particular study does not introduce either.

## Crediting a response

First measure the time of the initial persistent timing-guarded transverse alert on the **released event sequence**. An earlier response from the same sequence is never replaced by a later one with better attribution. Reference labels enter the evaluator after the detector emits its results. They check each packet-bearing observation contributing to both consecutive votes, including pre-change packets if the averaging window straddles onset. A reference on an intervening frame without a new position comparison is unnecessary.

| Output | Interpretation |
|---|---|
| `windows` | All intervention windows including non-decisions. In each overall row there are 144 windows, with repeated imagery and six noise draws per clip. |
| `no_evidence` | Windows without a verified usable comparison after onset. Silence here cannot establish agreement. |
| `raw`, `raw_in_time` | Windows where the monitor responded, and those where the first response reached the consumer within nine seconds, before attribution checks. |
| `unsupported`, `rejected_in_time` | First responses that failed attribution, and the subset delivered inside the deadline. |
| `measured`, `censored`, `delivered` | Verified first responses by exposure time, the subset delivered too late, and the subset delivered in time. |
| `control_alarm`, `delivered_quiet` | Unchanged counterparts with any early or later raw response and delivered responses whose unchanged counterpart stayed silent. A silent control can lack usable evidence. |
| `within_2s`, `within_5s` | Verified responses reaching the consumer by each deadline. The denominator is all windows. |
| `consumer_s`, `wait_s` | Time since onset and extra time since the triggering exposure. Percentiles include only verified responses delivered in time. |
| `vs250_both`, `vs250_gained`, `vs250_lost` | Matched delivery counts compared with waiting 250 ms. Positive `vs250_gain_s` means an earlier response among windows detected at both waits. |

The consumer clock includes the simulated transport and reorder budget. It excludes wall time for rendering, image inference and replay computation. For release and late counts read one setting and case at a time. Every case reuses the same arrivals. Do not pool these repetitions as independent observations. The experiment checks consistency under the simulated timing model and cannot diagnose interference.

## Reproduction

Use the project Python environment and verified cadence cache. The worker writes checked receipts and stops between blocks at the specified deadline. The report prints completed repeats until all 432 blocks are available.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(3).ToString("o")
python -m airwatch.delivery_campaign "$r/Cadence836" "$r/Delivery841" --until $until --repeats 6
python -m airwatch.delivery_report "$r/Cadence836" "$r/Delivery841"
```

For a reproducible archive, add `--publish <new-directory>` to the report command after completion. It records the plan, code hashes, a digest of the 10,800 results and the LF-normalized table checksum.
