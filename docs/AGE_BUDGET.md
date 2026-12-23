# How many position measurements survive an entire timing interval?

The [timing comparison](LAG_RESULTS.md) counts successes at each **single** assumed change in state age. If the count at +25 ms resembles that at −25 ms, the same observations need not be successful at both. A field clock error can also vary from one event to the next. This follow-up asks how many individual estimates meet the criterion throughout a specified interval.

## Measurement

Use the same 680 analytical development stations, four lateral and vertical changes and nine noise settings as Lag918. Do not change the release policy, fit, observation window, measured history, level fallback or camera associations. For every released step construct the existing bank of timing interpretations without consulting the true change in position or age. Evaluate after fitting. Retain silent, late and contaminated decisions in the denominator.

For each true age change (0 or +200 ms) assess three intervals of ±25, ±50 and ±100 ms around that value. This is an experiment on the accuracy of an **external** timing correction. Also test the identical 0 to +200 ms interval under both conditions, representing unresolved age. Fixing the actual change as the center for the first three analyses is an evaluation convention and cannot be used to set the receiver clock.

The interpreted vector is affine in the assumed age. The dot product with the true transverse shift is affine too. The error norm is convex. Consequently, if both endpoints give a positive dot product and a vector within 5 m of the target, every intermediate interpretation passes. Score each estimate by intersecting outcomes at both endpoints. Evaluate the two-second limit on the original optical release time. Use the existing seven-decimal metre error rounding. Scores describe the linear motion approximation, including the original measurement errors. They do not bound acceleration, unknown range, association error or causal attribution.

## Audit

A paired bit mask stores the outcomes from all eight Lag918 interpretations of one event. Bit zero refers to the smallest assumed age, with successive bits in increasing order. Aggregate equal masks within the same profile, family, axis, size and true delay. Verify each endpoint against the original archive, reject noncontiguous successes, and check the three nested timing intervals. Retain all denominators, including failures. Each interval reuses the same opportunities. No new validation footage or independent measurement histories enter this study.

## Findings

For the 200 ms increase in actual age, an exact correction gave 14,244 accurate responses. Assuming 175 ms and 225 ms separately gave 14,086 and 14,129. Requiring the **same observation** to succeed at every value in that interval left only **13,378**. The individual rates conceal 866 previously successful measurements that depended on where the clock error fell. This is a 3.54 percentage point loss across all 24,480 opportunities, larger than the loss at either single offset.

| External timing uncertainty | True change 0 ms | True change 200 ms | Both groups |
|---|---:|---:|---:|
| Exact | 14,249 | 14,244 | 58.2% |
| ±25 ms | 13,350 | 13,378 | 54.6% |
| ±50 ms | 12,095 | 12,096 | 49.4% |
| ±100 ms | 9,408 | 9,390 | 38.4% |
| Anywhere from 0 to 200 ms | 7,817 | 7,831 | 32.0% |

Each column uses 24,480 opportunities per row. The two conditions share histories. Prompt **direction** survived all these intervals on 20,663 and 20,671 opportunities respectively. The large differences concern precision. Even ±25 ms is only a planning target. Under nominal noise, the interval retained 5,000 of 5,080 exact-correction successes in 5,440 opportunities across both groups. After replacement with independent 6 m noise, it retained 1,035 of 1,224 in 5,440. Tighter timing alone cannot make an unreliable measurement history dependable.

## Reproduce

Use `python -m airwatch.age_budget` to verify all 48,960 opportunities from [patterns](metrics/age_922/patterns.csv), the [paired summary](metrics/age_922/summary.csv) and the Lag918 marginals. Run `python -m unittest airwatch.test_age_budget` to check the endpoint logic. With local development receipts, choose a new directory and an explicit deadline to rebuild.

```powershell
$until = (Get-Date).ToUniversalTime().AddMinutes(10).ToString("o")
python -m airwatch.age_budget --source Results/Recognition/weather/Gate902 --publish Results/AgeAudit --until $until
```
