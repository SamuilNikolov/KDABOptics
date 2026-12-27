# Can one detector handle both ordinary timing and a shared queue?

The [timing-based switching study](RECEIPT_SWITCH.md) tests a way to choose between the two at each possible camera response.

**No single screen won both comparisons.** On ordinary synthetic 1 Hz data the existing camera check produced 957 strict hits against the learned blend's 511. With a shared delay the counts reversed to 255 versus 397. The blend also reduced unshifted responses in the shared delay case from 326 to 22.

We froze the thresholds and coefficients from the [first scan study](SPLIT_SCAN.md) before generating these timing draws. The [transfer evaluation](../airwatch/scan_transfer_results.py) checks the model hash. This tests a change in the timing distribution on the same ten synthetic aircraft clips. It is not a real-world validation.

[All screens, sizes, timing offsets and paired uncertainties](metrics/pulse/scan_transfer.csv)

## First responses

Each cell shows **strict hits / control responses** for 2,880 signed shifts and 1,440 controls. A strict hit requires verified post-onset optical association, correct direction, absolute error at most 5 m and a quiet matched control. All scan variants below use the 2% development target. The reference is the unchanged camera-supported path detector.

| New timing condition | Reference | One boundary | One or two | Learned blend |
|---|---:|---:|---:|---:|
| Ordinary | 957 / 1 | 576 / 0 | 571 / 1 | 511 / 2 |
| Speed drift | 747 / 3 | 515 / 0 | 514 / 4 | 489 / 2 |
| Shared queue | 255 / 326 | 305 / 0 | 336 / 3 | 397 / 22 |
| Queue and speed drift | 265 / 285 | 308 / 6 | 333 / 8 | 387 / 38 |
| Irregular emissions and queue | 230 / 324 | 283 / 0 | 299 / 3 | 371 / 26 |
| High receipt loss and queue | 187 / 258 | 262 / 0 | 293 / 2 | 354 / 16 |
| State age change before transmission | 216 / 387 | 283 / 14 | 305 / 25 | 379 / 32 |

The blend lost 15.49 percentage points in strict hits on ordinary data (paired SE 0.56) and gained 4.93 points under shared delay (SE 0.82). Allowing two boundaries instead of one changed the physical score by −0.17 points (SE 0.12) on ordinary data and +1.08 points (SE 0.15) under shared delay.

Across all seven conditions the blend gained just 31 strict hits out of 20,160 shifts (+0.15 points, SE 0.46). It reduced control responses by 1,446 out of 10,080 (−14.35 points, SE 0.62). The simulation gives five out of seven scenarios a timing disruption. These are deliberately challenging conditions with no assumed field prevalence. Keeping the reference as default avoids a large regression on ordinary data.

## Paired replay

Each draw uses a nominal 2 Hz pulse schedule and a keyed side receiver for a 1 Hz API. Under a shared queue the receiver timestamp also moves by the API's delay of 160–640 ms. With ordinary timing the position and velocity retain signed state timing error even though no extra delay step is imposed. Irregular timing accumulates up to ±160 ms jitter per interval. The high-loss case removes 40% of receiver observations instead of 15%. In the state-age case position and velocity become older together while receipt timing is unchanged. Speed drift ramps to a signed 0.75–3.25 m/s over two seconds and leaves positions unchanged.

The new 144 seeds form twelve blocks spanning 15, 25, 40 and 60 m changes at offsets of −2, 0 and +2 seconds. All clips, signs, conditions and methods stay paired within a block. Standard errors describe timing variation across these blocks. The control is shared between the two signs. The 30,240 simulated arms each cover up to 16 seconds. Raw candidate generation took 4 min 3 s of wall time on the development laptop while other jobs were running.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.scan_transfer_trials "$r/Cadence836" "$r/ScanTransfer" --until $until
python -m airwatch.scan_transfer_results "$r/ScanTransfer" "$r/scan_transfer.csv"
python -m unittest airwatch.test_scan_transfer airwatch.test_split_scan
```

Run with the original local cache and fresh output paths. Only aggregate statistics are published.
