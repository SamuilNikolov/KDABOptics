# Testing a local estimate of report noise

The [two-window comparison](BLOCK_CONTRAST.md) exposed a tradeoff. A fixed scale suitable for fast 3 m noise can produce many false peaks at 6 m noise. Applying a large allowance to every observation misses shifts that are visible when noise is lower. The work here tests whether local evidence about noise can recover some of those missed responses. It is a development experiment.

## Proposed measurement

Keep the eight reports before and six reports after each candidate split, including their actual timestamps. The point being tested is the middle of three adjacent scores. It becomes available on the following report. A candidate needs the earlier Timed rule, including directional agreement and the full ±250 ms apparent motion allowance. Re-evaluate only these candidates.

For each position component, allow an unknown quadratic trajectory and an unknown step at the split. This prevents the hypothesized translation or ordinary acceleration from counting directly as unexplained scatter. For each covariance model, evaluate the restricted Gaussian likelihood of the remaining variation. Whiten the first sample using the assumed stationary standard deviation. Whiten subsequent samples using the actual time separation and a first-order autoregressive model. Include both the noise determinant and the determinant of the whitened design Gram matrix. The residual likelihood sums the three component contributions. A dense covariance calculation serves as the reference test.

Use the same six position models as the block study. The shortest history contains 14 reports, the longest 30. Both end on the candidate maximum. The longer history retains the final six-sample split. Keep all models within a specified amount of the best minus twice log likelihood. For a rule requiring both windows, a higher-noise model accepted by either window increases the required displacement. Missing long history disables that addition. Retain the limited scale as a minimum. The angular error terms and the report range used to scale them stay unchanged.

| Addition | 14-report tolerance | 30-report tolerance | Required score |
|---|---:|---:|---:|
| Best14 | 0 | — | 4.75 |
| Plausible14 | 4.61 | — | 4.75 |
| Cautious14 | 9.22 | — | 4.75 |
| Plausible30 | — | 4.61 | 4.75 |
| Dual30 | 4.61 | 4.61 | 4.75 |
| Strict30 | 9.22 | 9.22 | 5.25 |

The two tolerances correspond roughly to relative likelihood ratios of 0.1 and 0.01. These are heuristics. The sampled track, camera and aircraft dynamics need not follow any of the six models. The angular uncertainty and position errors are not independent once range or association is wrong. The score has no guaranteed false alarm probability.

All methods keep Angle60, which combines a conservative sustained level with a short jump test. The six additions also retain Robust 4.5 as a fallback. Dual5 and Strict5 use the corresponding two-window additions with Robust 5 instead. Both fixed fallbacks run separately for comparison. The additional stronger fallback was included after a pilot control circuit produced spurious peaks under 6 m noise at correlation 0.8.

## Combined controls

Adaptive892 tests the union of all branches on the same 5 Hz report sequence. A block peak can be absorbed by an active level, create a new episode, or join two existing episodes. The test counts actual starts after combining the decisions, individual block peaks, active samples contributed by the block alone, and starts attributable to those extra samples. It also counts clusters with a 10 s separation. Every setting covers 30 draws on each of five circuits, or 31 simulated hours per method. The nominally unshifted controls have no persistent geographic translation.

Twelve settings follow Block889 with different draws. Two further settings introduce 6 m errors with correlations 0.55 and 0.8, between grid values. A third alternates every ten seconds between fast 3 m errors and 6 m errors at correlation 0.65. The two processes share innovations. This sudden switch does not simulate arbitrary radio or receiver failures. All settings belong to development, including the pilot draws.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_adaptive_contrast airwatch.test_adaptive_controls
python -m airwatch.adaptive_controls "$r/Adaptive892" --until $until
```
