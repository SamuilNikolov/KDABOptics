# A displacement before identity is resolved

[The measurement](SIGHT_ENVELOPE.md) asks whether the report could agree with **any measured direction**, conditional on the target being visible and on specified motion, timing, camera and position error allowances. It can give a lower bound when the normal tracker cannot acquire the aircraft. It cannot identify that aircraft. An absent target or a systematic calibration error can invalidate it.

## What was measured

[Sight906](metrics/sight_906/summary.csv) includes 110,592 comparisons on 24 synthetic clips. Each intervention and assumption has 1,728 opportunities across six report profiles and twelve draws per clip. There are 288 per profile. The same recordings are reused throughout. Earlier associations were discarded. A response requires three consecutive positive lower bounds for the measured transverse magnitude.

Each cell below shows **raw responses / responses with all assumptions satisfied** on the first triple. Only the first number is available without simulator truth. The second is an offline check that the true target was detected within 0.12° and that the simulated noise and motion were inside the stated budgets throughout the triple. No invalid response was replaced by a later one.

| Assumptions | Unchanged | Delay only | 150 m radial | 25 m lateral | 50 m lateral | 100 m lateral |
|---|---:|---:|---:|---:|---:|---:|
| 12 m, synchronized | 97 / 0 | 100 / 0 | 95 / 0 | 1,726 / 1,291 | 1,728 / 1,249 | 1,728 / 1,254 |
| 12 m, ±250 ms | 0 / 0 | 0 / 0 | 0 / 0 | 43 / 0 | 1,727 / 1,287 | 1,727 / 1,256 |
| 24 m, synchronized | 0 / 0 | 0 / 0 | 0 / 0 | 1,056 / 1,048 | 1,728 / 1,723 | 1,728 / 1,726 |
| 24 m, ±250 ms | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1,395 / 1,390 | 1,702 / 1,700 |

The tight synchronized setting produced 97 indications on the unchanged controls. In all 97, the simulated report noise exceeded the assumed 12 m tolerance on at least one of the three packets. The check cannot independently detect those tolerance violations in live use. The delay-only condition deliberately breaks the synchronized assumption. The wider synchronized setting did not trigger on those delays but still lacked motion support in all 1,728 fixed-time comparisons.

With a 90 m/s motion bound, allowing 250 ms costs 22.5 m of additional tolerance. At 25 m lateral the 12 m clock-aware rule had 43 indications, all outside its position budget. The wider clock-aware rule produced none. Synchronization is crucial to this approach. Reducing the allowance merely to obtain a response would undermine its interpretation.

## How informative was the bound?

Under nominal noise and the tight synchronized setting, the 25 m lateral case yielded 288 supported first indications in 288 opportunities, with median delay 0.451 s after the cold start. The separate medians of the lower and upper endpoints were 6.82 and 44.09 m. A true value of 25 m can fit a broad interval. With the same reports and the 250 ms allowance no first indication survived.

At the fixed packet around four seconds, the nominal synchronized 25 m case retained positive bounds with audited support in 267 of 288 opportunities. There were multiple candidate directions on 92 of 288 observations. The intervals take the hull across the candidates, so a single extra direction can erase a positive bound or increase its upper endpoint. These are conditional magnitude ranges, not signed vectors or estimates of geographic altitude.

The [earlier cold-link study](LINK_AGE.md) had zero verified assigned measurements for 25 m. The new result answers a different question. An unassigned contradiction can coexist with an identity abstention. Operational use would require independent checks of visibility, timing, location tolerances and optical calibration. A contradiction alone establishes neither deliberate spoofing nor jamming.

Audit with `python -m airwatch.check_sight`. See the [frozen inputs and table digest](metrics/sight_906/manifest.json).

## Replaying a contested example

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.sight_film "$r" "$r/Optical907"
```

The 24-second local film uses the 1280 × 720 stock DA42 heavy-rain departure from NativePair811. The two-times crop and original view use the same stored pixels. The plotted position is the latest reported point projected into that camera. The graph uses a 12 m allowance and synchronized clocks. It starts without a prior link seven seconds into the source, at the simulated 25 m left shift. At the third qualifying observation, 0.433 s after onset, the conditional interval was 1.38 to 38.46 m. It briefly included zero again at the next observation.

A second aircraft appears nearby. The ordinary Robust 4.5 comparison had no indication. The [historical comparison](HISTORICAL_PAIR.md) preserved the prior link provisionally and measured 26.73 m left and 1.90 m down after 1.267 s, a vector error of 2.57 m. This is nominal draw 1 selected to illustrate disagreement under competition. The displayed position check is independent of identity assignment. The signed estimate depends on earlier optical support. Neither operation can certify the aircraft identity. The film uses the original stored development replay and does not show the pending confirmation study.

The exporter checks the selected Block891, Historical900 and Sight906 receipts, matches optical timestamps to the native recording and validates decoding all 720 output frames at 30 fps. The output folder includes a contact sheet, chart, 80-packet timeline and checksums. The video remains local.
