# When does a larger shift make the aircraft harder to match?

The [follow-up on first-report distance](ENDPOINTS.md) tests why this baseline underestimated large shifts and evaluates a correction on new timing draws.

**At 65–120 m of simulated along-track displacement the camera still linked to the right aircraft at least once in 89.75% of histories with both measurement aids.** That fell by 10.00 percentage points (paired SE 0.56) from the 10–25 m band. Three usable links remained in 80.42%, down 14.83 points (SE 0.60). The study gives a range of outcomes across repeated synthetic approaches. It does not identify a universal distance at which association fails.

**The amount of the shift was much harder to recover.** With both aids the original verified rule supported a lower limit above 10 m in 1,575 of 2,400 large shifts. It estimated the distance within 5 m in only 370. Its average magnitude bias on supported shifts was −37.21 m. The fitted joint correction reduced this bias to −27.01 m but cut the within-5 m count to 152.

[Link availability](metrics/pulse/aid_links.csv) · [Displacement estimates](metrics/pulse/aid_range.csv) · [Point correction design](AID_DISTANCE.md)

## Matched outcomes

Every row covers 2,400 shifted histories. A link is verified if the simulated identity agrees with the associated optical track. A usable link also passes the current ray geometry checks. Three usable links need not be consecutive. Support requires at least one claim above 10 m with every such claim within the current verified directional displacement and a quiet control. Within 5 m refers to the original point estimate at the first such claim.

| Extra measurements | Size | Any verified link | Three usable | Supported | Within 5 m |
|---|---|---:|---:|---:|---:|
| Neither | 10–25 m | 2,389 | 2,263 | 26 | 0 |
| Neither | 25–65 m | 2,345 | 2,191 | 286 | 9 |
| Neither | 65–120 m | 2,168 | 1,972 | 1,026 | 193 |
| Position clock | 10–25 m | 2,394 | 2,284 | 159 | 83 |
| Position clock | 25–65 m | 2,371 | 2,236 | 1,125 | 732 |
| Position clock | 65–120 m | 2,141 | 1,929 | 1,469 | 432 |
| Clock and camera references | 10–25 m | 2,394 | 2,286 | 270 | 171 |
| Clock and camera references | 25–65 m | 2,389 | 2,261 | 1,391 | 855 |
| Clock and camera references | 65–120 m | 2,154 | 1,930 | 1,575 | 370 |

A history can include both a verified and an uncertain link. With both aids, 36 large-shift histories contained an unverified link. Some histories lack a usable association because of missed observations, geometry or timing. Lack of a verified link is not a count of wrong identities.

## Does a correction learned on smaller shifts transfer?

Without extra measurements, the joint correction improved the middle band from 9 to 92 estimates within 5 m, up 3.46 points (SE 0.21). On the largest shifts this reversed from 193 to 104, down 3.71 points (SE 0.91). Mean absolute error rose from 17.94 to 24.80 m. With both aids, it reduced mean absolute error in the large band from 37.81 to 27.17 m while the within-5 m rate fell by 9.08 points (SE 0.83). A smaller mean error does not ensure more precise estimates.

The verified rule flagged 9 of 1,200 unshifted controls without either aid and zero with the extra clock, with or without reference bearings. These are the same controls across sizes. In the large band with both aids, 24 of 1,200 triplets still contained a claim above its verified displacement.

## Design and replay

Use the [original measurement study](MEASUREMENT_AIDS.md) with its frozen models and nominal 2% setting. Each of 120 new seeds on ten reused clips draws a size uniformly in each of three nonoverlapping bands with lower endpoints included. The largest band lies outside the 10–65 m training support. The same scene, timing errors, speed bias, outage and starting times apply across sizes and equipment. The estimate never receives the magnitude or identity. Link scoring counts only observations after the imposed shift begins. Paired errors use ten blocks of twelve seeds. None of these results establish operational reliability.

Use fresh output names with the local optical cache.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.aid_range_trials "$r/Cadence836" "$d/AidRange" --until $until
python -m airwatch.aid_range_results "$d/AidRange" "$d/aid_range.csv"
python -m airwatch.aid_range_links "$d/AidRange" "$d/aid_links.csv"
python -m unittest airwatch.test_aid_range
```

The 32,400 held histories cover up to 16 simulated seconds each. Saved blocks spanned 02:53:08 to 02:57:40 UTC on 27 December 2026, 4 min 32 s excluding the first block and scoring.
