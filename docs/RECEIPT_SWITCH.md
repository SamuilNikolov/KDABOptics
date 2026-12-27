# Choosing the optical check from receiver timing

The [irregular-clock follow-up](PHASE.md) tests whether accumulated jitter explains apparent phase changes. The [background timing study](STATION_GAP.md) tests shared queues using other streams without seeing their positions.

**Under a shared queue, switching reduced unshifted responses from 272 to 64 and increased strict hits from 214 to 267.** On ordinary timing it retained 773 strict hits against 779 from the reference. It did not resolve a stale state that was already old before transmission.

The [frozen transfer comparison](SCAN_TRANSFER.md) found a tradeoff. The ordinary camera detector kept more accurate responses when timing was stable. A more conservative physical screen suppressed many false responses when the receiver shared a new delay with the API. Here we ask whether a change in the arrival pattern tells us when to switch between them. The detector has no independent measurement timestamp.

[All comparisons](metrics/pulse/receipt_switch.csv) · [Timing mixtures](metrics/pulse/receipt_mixture.csv) · [Frozen calibration](metrics/pulse/receipt_switch.json)

## Held results

Each cell shows **strict hits out of 2,400 shifts / responses on 1,200 controls**. The primary switch uses the joint timing statistic to select between the existing reference and the physical one-or-two-boundary scan. The primary comparisons are ordinary timing and the shared queue starting.

| Condition | Reference | Always scan | Switch |
|---|---:|---:|---:|
| Ordinary | 779 / 1 | 471 / 1 | 773 / 1 |
| Queue begins | 214 / 272 | 286 / 0 | 267 / 64 |
| Queue and speed drift | 209 / 236 | 269 / 3 | 250 / 52 |
| Queue clears | 152 / 173 | 216 / 2 | 185 / 50 |
| High receiver loss and queue | 170 / 202 | 264 / 1 | 215 / 71 |
| Irregular intervals, no queue | 784 / 1 | 460 / 0 | 569 / 0 |
| Irregular intervals and queue | 189 / 261 | 248 / 0 | 242 / 83 |
| Hidden state age | 186 / 310 | 276 / 19 | 189 / 310 |
| Exactly one period of delay | 81 / 440 | 253 / 0 | 91 / 436 |

On queue onset, switching versus the reference gained 2.21 percentage points in strict hits (paired SE 0.57) and cut control responses by 17.33 points (SE 0.72). On ordinary timing strict hits changed by −0.25 points (SE 0.19), with no change in control responses. The alternative joint switch to the learned blend produced 315 hits with 74 control responses on queue onset, and 772 hits with one control response on ordinary timing.

The timing pattern matters. Under the irregular interval condition, even without a queue, accumulated ±100 ms interval jitter can look like a phase change. A 500 ms increase can look just like a missed emission. If the position itself gets older while the emission schedule stays the same, the receiver sees no timing change at all. Across all 13 conditions, switching gave 4,777 strict hits versus 4,790 for the reference, and 1,266 control responses versus 2,155. The timing switch remains an optional diagnostic.

For a hypothetical mix of **95% ordinary histories and 5% shared queue onset**, the calculated control response rate fell from 1.21% to 0.35%. The strict hit rate went from 31.28% to 31.15% (−0.13 points, SE 0.17). Always scanning would have lowered the control rate to 0.08% but retained only 19.24% strict hits. The mixture here concerns timing conditions, not how frequently a real spatial discrepancy occurs.

## Decision rule

At each possible response, take up to 32 distinct receiver capture times from the past 18 seconds, using only receipts delivered by that decision. The nominal period is 500 ms. Represent each time modulo the period as a unit vector in the plane. The magnitude of the sum measures how well those times cluster at one phase.

For every split leaving at least four receipts on either side, add the two resultant lengths and subtract the resultant length over all receipts. Multiply this improvement by the cube of the smaller within-side concentration, where concentration is resultant length divided by count. The maximum is the joint score. With fewer than eight receipts the joint score is zero. A constant shift in the clock origin does not affect the statistic. Other variants use the phase change alone, gap irregularity, a combined rule or logistic regression.

When the joint score exceeds its development cutoff, take the physical one-or-two-boundary decision at its frozen 2% target. Otherwise keep the existing camera path response. This choice is recomputed at each release before taking the first response. The alternative blend uses a [learned distance and sign screen](SPLIT_SCAN.md). The switch sees only receipt statistics. The optical screens still require linked observations. No switch sees the scenario, true change time or future observations.

## Test design

Use 14 synthetic development clips. Fit the logistic model on the first 12 seeds, with 7,883 potential response rows labeled by queue condition. Some rows precede the change. Calibrate each timing cutoff on the next 12 seeds at the 98th percentile of each history's maximum among possible responses. Include all three arms under ordinary timing, speed drift and increased receipt loss, retaining silent histories. This is a frequency target for switching under regular emission timing. It is not a 2% false-alarm guarantee. Generating development and held checkpoints took 7 min 59 s of wall time during concurrent work. The 46,800 held replay arms reuse short observations of up to 16 s.

The held study uses 120 new timing draws on ten separate synthetic clips with a nominal 1 Hz API. Pairs include both displacement signs and a zero-shift control. Each draw tests 13 timing conditions. The 15, 25, 40 and 60 m magnitudes cross three offsets relative to the nominal delay switch. Ten complete blocks of twelve seeds preserve pairing across all shared disturbances. The [receiver schedule](PULSE_CLOCK.md) includes irregular emissions, queue recovery, increased loss, a full-period delay and older state before emission. Speed drift uses the [transfer model](SCAN_TRANSFER.md).

Strict hits require a verified first response after onset, correct sign, error at most 5 m and a silent matched control. Response counts on unshifted histories include cases where the data really were stale. Scoring describes synthetic spatial discrepancies and cannot establish a cause. The mixture table combines per-block totals for two scenarios with identical denominators before estimating uncertainty. Fractions are sensitivity assumptions and do not estimate how often these conditions occur.

## Offline replay

Use a local [keyed receipt](POSITION_JOIN.md) JSONL recording with frame, position_receipt, report and tick events in delivery order. The side receiver needs a nominal 2 Hz clock on the same time base. Use a unique opaque position token at both sources. The optional CLI returns the first response, the chosen detector, timing score and actual release time, or a null result. It does not change the testbed default.

```powershell
python -m airwatch.receipt_switch_stream --events episode.jsonl --id TARGET --rule joint --mode both
```

To reproduce the study with the local optical cache, use fresh output names and a deadline within ten hours.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.receipt_switch_trials "$r/Cadence836" "$r/Receipt" --until $until
python -m airwatch.receipt_switch_results "$r/Receipt" "$r/receipt.csv" --split test --save-model "$r/receipt.json"
python -m airwatch.receipt_mixture "$r/Receipt" "$r/mixture.csv"
python -m unittest airwatch.test_receipt_switch
```
