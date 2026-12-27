# What happens when position timestamps disappear?

The [measurement clock experiment](STATE_STAMP.md) showed that directly mixing corrected points with uncorrected points could create apparent shifts. This follow-up compares carrying the last measured age, skipping missing observations and buffering them for a later timestamp. All extra timestamps are hypothetical. No live source is assumed to supply them.

## Held results

**Carrying the last measured lag was competitive with waiting.** When state age increased, interpolation recorded 453 strict first hits against 444 with immediate carry. The gain was 0.38 percentage points with paired SE 0.64. By six seconds interpolation was behind by 0.63 points (SE 0.79). It did reduce responses on unshifted controls by 0.92 points (SE 0.34). We do not find a clear strict-hit advantage to paying the buffering cost here.

| Age onset policy | Strict hits / 2,400 | By six seconds | Responses on 1,200 controls |
|---|---:|---:|---:|
| Uncorrected fallback | 121 | 108 | 148 |
| Filtered hold | 293 | 254 | 73 |
| Skip | 73 | 48 | 0 |
| Immediate carry | 444 | 392 | 44 |
| Delay only | 434 | 348 | 44 |
| Linear | 453 | 377 | 33 |
| Complete timestamps | 842 | 786 | 0 |

Linear gained 6.67 points over the earlier filtered hold (SE 1.21). Against delay alone the gain was 0.79 points (SE 0.64). Complete timestamps retained a substantial advantage over all missing-data policies. On age recovery, immediate carry and linear gave 421 and 434 hits. With speed drift at onset they gave 385 and 398. Under baseline timing they gave 595 and 635.

The [aggregate table](metrics/pulse/tag_gap.csv) includes all ten policies, size strata and the later revision. The 144,000 replay arms took about 7 min 23 s of wall time to generate on this laptop alongside other work. The timing draws reuse the same clips. Uncertainty is conditional on that camera sample.

## Clock handling

Each API position keeps its existing comparison epoch. When a measurement timestamp is available, estimate lag as comparison epoch minus measured time. Project along reported velocity by this signed lag. During gaps the clock estimator sees only the release sequence, comparison epochs and available measurement timestamps. It never sees the positions, images or injected shifts.

| Policy | Behavior when a tag is unavailable |
|---|---|
| missing | Use the uncorrected point |
| hold | Reuse the previous filtered lag for up to 2.25 s, then use the uncorrected point |
| ms50 | Complete, noisy timestamps for comparison |
| skip | Discard the point |
| carry | Carry the last observed lag for at most 4.25 s, then discard |
| wait_only | Same lag as carry, charged the buffering delay |
| nearest | Use the temporally closer of the two bracketing lags |
| linear | Interpolate lag linearly at the missing comparison epoch |
| guard | As linear, but drop interpolations spanning a lag change above 300 ms |
| smooth | As linear, with a filtered preceding lag and smoothing of measured positions' lag estimates |

Buffered policies wait at most 1.8 s after arrival and never beyond 2.85 s after the comparison epoch. They release waiting points only when a tagged report arrives or a timeout expires. The next usable measurement may be no more than 3 s ahead in comparison time. Interpolation falls back to the one available neighbor. If neither is usable the position is discarded. The delay-only control never uses the next lag. The clock bridge records simulated release deadlines, so an online implementation needs a timer even between reports.

## Design

Use new seeds on the ten held synthetic clips with the same hidden-age, drift, receiver loss and signed shift model as the measurement clock experiment. Position-time error has a nominal scale of 50 ms. Remove 30% of timestamps plus a 2.5 s contiguous outage. The complete-clock comparison uses identical timing noise without the mask. Include baseline, age onset, age recovery and age onset with speed drift. Pair every policy on the same noise, missingness, size, sign, optical exposures and unshifted control. Group uncertainty over ten complete blocks of twelve timing seeds.

The primary comparison is linear interpolation versus immediate carry on age onset. Include the earlier filtered hold and delay-only controls. A strict hit requires verified post-onset association, correct initial and current signs, error at most 5 m and a silent paired zero-shift control. First responses must occur during the 16 s replay. A strict hit by six seconds at the first horizon includes the entire buffer delay. At the later horizon that column refers to the time of the initial response only.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.tag_gap_trials "$r/Cadence836" "$r/TagGap" --until $until
python -m airwatch.tag_gap_results "$r/TagGap" "$r/tag_gap.csv"
python -m unittest airwatch.test_tag_gap
```

Use a fresh output folder with the local synthetic optical cache.
