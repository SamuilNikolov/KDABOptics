# Counting every opportunity for a false confirmation

The [training comparison](CLOCK_TRANSFER.md) tests whether the same reported position can produce a consistent displacement estimate despite changes in velocity timing.

**The sampling time of the velocity field mattered even when every reported position was identical.** In a paired synthetic 1 Hz test, accepting any of four looks produced 30 false backward confirmations with velocity sampled alongside position and 228 when velocity was fresher. Requiring two looks with new evidence and calibrating across the whole episode reduced that to 0 and 14. This also lost about half the supported detections.

[Episode outcomes](metrics/pulse/review_watch.csv) · [Paired rule comparisons](metrics/pulse/review_watch_pairs.csv) · [Paired clock changes](metrics/pulse/review_watch_clocks.csv) · [Calibration](metrics/pulse/review_watch.json)

## Local demonstration

```powershell
python -m airwatch.review_watch_stream --demo -210 --delay 2.8
python -m airwatch.review_watch_stream --demo 0 --delay 6 --rule any --calibration original
python -m airwatch.review_watch_stream --demo 0 --delay 6
python -m airwatch.review_watch_stream --demo -160 --delay 2.8
```

The first command resolves a backward shift at the six-second review and estimates −221.38 m at the original comparison. The second falsely confirms an unshifted but old report. The default withholds it in the third. The fourth demonstrates a real shift that the default misses. A quiet output gives no assurance that the position is correct.

The replay accepts the same [short local event stream](API_HIDDEN.md) with `--events file.jsonl --id ID`. It emits at most one resolution. The original comparison, first candidate, evidence cutoff and processing tick are distinct. A backward amount still refers to the original comparison. `no_resolution` includes pending deadlines if input stops early. Forward calls are unchanged. This research replay leaves the live defaults alone.

## What changed

The [previous experiment](BRIDGE_REVIEW.md) tested each review separately. A system that alerts on the first positive review has four opportunities to make a mistake. This study measures that cumulative risk on each complete history. All underlying networks and the initial optical candidate are frozen. No candidate can qualify unless the original interval ends below −10 m.

Each cell shows **false backward confirmations / supported detections**. Each count has its own denominator of 10,800. Support requires a verified backward discrepancy greater than 10 m on the backward arm and a completely silent raw control. All rows use the fused update and the one-per-thousand target.

| Rule | Shared sample time | Fresher velocity | Earlier balanced test | Earlier extreme test |
|---|---:|---:|---:|---:|
| Immediate motion test | 7 / 656 | 39 / 674 | 2 / 666 | 245 / 169 |
| Six-second review only | 14 / 1,021 | 162 / 1,096 | 7 / 962 | 409 / 264 |
| Any positive look | 30 / 1,131 | 228 / 1,223 | 12 / 1,078 | 721 / 299 |
| Two positives, repeats allowed | 9 / 871 | 84 / 929 | 4 / 846 | 366 / 227 |
| Two distinct positive looks | 6 / 787 | 69 / 840 | 4 / 767 | 321 / 197 |
| Two consecutive distinct positives | 4 / 709 | 55 / 764 | 3 / 711 | 249 / 185 |
| Any positive, episode calibration | 1 / 675 | 38 / 721 | 0 / 646 | 136 / 181 |
| **Two distinct, episode calibration** | **0 / 542** | **14 / 575** | **1 / 519** | **102 / 122** |
| Two distinct, stricter of two calibrations | 0 / 178 | 0 / 169 | 0 / 167 | 2 / 44 |

When only velocity timing changed, the false rate for any positive look rose by 1.83 percentage points (paired SE 0.23). With the default two distinct looks and episode calibration, the rise was 0.13 points (0.04). All 14 false calls on the fresher-velocity test came from scenarios with potential extra lag of 3.6–4.8 s. Even under nominal conditions, the observed count exceeded the calibration target of 10.8 per 10,800.

The default deferred supported decisions by an average of 2.93 s and 3.01 s respectively from the first candidate, measured to the evidence deadline. Actual delivery can take longer. In the fresher-velocity test it gave 1,192 verified detections. Of these 1,183 lacked a resolved backward call in the paired control, 575 had a completely silent raw control and 76 also estimated the displacement within 5 m. Only three of 2,700 shifts in the smallest 10–60 m band passed the strict support test. None of those three was within 5 m.

Adding optical residuals was useful in this example. With nominal calibration and two distinct positives, the fresher-velocity panel gave 26 false confirmations and 489 supported detections using later reported motion, 14 and 599 using later optical residuals, and 14 and 575 using both. Every variant still needs the initial camera observation. These comparisons are exploratory. They cannot establish which method is preferable at another airport.

## How the sequential rules work

At the first candidate and at +1.5, +3.5 and +6 s, the replay divides each motion or review score by its original stage-specific cutoff. A ratio above one passes that stage's original test. These ratios are ranking statistics, not probabilities. The initial rule considers the first comparison only. The last rule considers only +6 s, including the original fallback if no further evidence arrives.

* `any` accepts the first crossing. `fresh` additionally requires the first look or a newer linked fix with a strictly newer latest exposure than all previous looks.
* `twice` accepts at the second positive look. Repeated looks can count even if no observations were added.
* `distinct` requires two positive fresh looks. `consecutive` also rules out an intervening negative fresh look. A repeated view neither confirms nor breaks a sequence. The looks share history and are correlated.

For episode calibration we compute the maximum statistic over the four looks on each unshifted control. For two positives the statistic is the smaller of the two qualifying ratios. All rules can run incrementally. Missing candidates contribute zero. A separate control panel of 8,064 histories sets the threshold at rank `ceil((n+1) × (1−α))`. Threshold comparisons are strict. The nominal panel uses extra lag draws from 0.1–4.8 s. The long panel maps the same percentiles to 4.8–6 s. Velocity timing is randomly selected between the two clock modes per clip and seed. The stricter option takes the larger cutoff. For fused distinct looks at the 0.1% target, the nominal and long cutoffs were 1.2063 and 1.6762. We also publish a 0.5% target and four alternative update methods.

The two new test panels use identical seeds 877008–877127, ten held clips, nine conditions and three matched arms. Velocity either follows the hidden position age or retains its nominal epoch. Both retain velocity bias and noise. Position, injected shift axis, snapshot eligibility and camera input are kept fixed. The downstream association may legitimately differ. Calibration uses the 14 training clips and independent seeds 878000–878063. The first four test seeds were audited across 360 matched scenarios and 4,622 retained reports. Exactly 2,562 velocities differed by more than 0.000001 m/s. Positions, pulse schedules, axes, camera deliveries and retained snapshot maps matched. The no-extra-age case had no outcome changes across the full paired analysis.

The four earlier timing panels are reused sensitivity checks. Standard errors use ten blocks of twelve timing seeds, keeping paired conditions, arms and clips together. They exclude variation from retraining, threshold fitting, different sites or actual reception conditions. The old and new timing distributions are synthetic. A position mismatch alone cannot identify its cause.

## Reproduction

Use the [earlier timing archives](BRIDGE_REVIEW.md), the published models and fresh output names. The sequential verification reads the published calibration.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
foreach ($split in 'together','separate') {
    python -m airwatch.review_clock_trials "$r/Cadence836" "$d" $split --until $until
}
foreach ($split in 'nominal','long') {
    python -m airwatch.review_control_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.review_watch "$d" "$d/review_watch.json"
python -m airwatch.review_watch_results "$d" "$d/review_watch.csv" "$d/review_watch_pairs.csv" "$d/review_watch_clocks.csv" --model "$d/review_watch.json"
python -m airwatch.review_watch_check "$r/Cadence836" "$d"
python -m unittest airwatch.test_review_watch
```

On 27 December 2026 UTC both 32,400-history test runs started at 05:43:16 and finished at 05:49:12 and 05:49:11 respectively. Nominal and long calibration controls ran 05:45:08–05:47:42 and 05:47:42–05:50:02. Each history simulates at most 16 seconds. Threshold fitting took about 4 seconds and the aggregate evaluation took 36 seconds of wall time.

Sequential verification cycled through all 210 method, budget, rule and calibration combinations in each panel. It checked 519 and 520 backward candidates, matching all 68 and 89 resolutions respectively, with maximum numerical difference below 0.00001. CPU p95 per input call was 3.08 and 3.12 ms over 5,682 and 5,640 calls respectively. These measurements exclude final clock flush, camera rendering, image processing, association and I/O.
