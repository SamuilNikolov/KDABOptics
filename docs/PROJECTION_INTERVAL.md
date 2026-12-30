# A common time error can change which encounters warn

**Of 498 new forward warnings at the nominal alignment, 454 persisted over ±25 ms. Allowing a further 100 ms of unreported delay reduced this count to 408.** In 52 of the 90 lost cases, the unchanged control warned somewhere in the wider interval. In 37, the shifted track no longer produced a warning at every alignment despite a quiet control. Only one lost paired support. This distinction matters when attributing a response to a change in reported position.

[Prespecified analysis](PROJECTION_INTERVAL_PLAN.md) · [80 aggregate rows](metrics/projection_interval.csv) · [Calculation](../airwatch/projection_interval.py) · [Archive builder](../airwatch/projection_interval_study.py) · [Tests](../airwatch/test_projection_interval.py)

## One alignment per encounter

We retained the [original detector tracks](REPORT_PROJECTION.md), simulated reports and fixed threshold of five. We varied the requested image time by one common offset throughout each twelve-report replay. The first interval reproduces the [±25 ms analysis](PROJECTION_RETIMING.md). The second spans −125 to +25 ms. It allows a common additional age between 0 and 100 ms on top of that camera allowance. Negative offsets request earlier exposures. The intervals concern changes to the query. They do not bound all sources of timing error. No alignment was fitted to the residual.

Each replay contains three disjoint four-receipt windows. At any one offset each window needs at least two usable reports with identical membership across the two streams. The contributing reports may change with the offset. A control event requires a [complete replay](PROJECTION_ENCOUNTER.md) with at least one warning. A displacement event requires all three control windows to be quiet and at least one corresponding shifted warning. This paired definition requires a simulated control that a field observer would lack.

| Guarded, shared timing | Eligible at zero | Events at zero | Persistent over ±25 ms | Persistent over −125 to +25 ms | Possible over −125 to +25 ms |
|---|---:|---:|---:|---:|---:|
| Unchanged | 3,445 | 474 | 456 | 436 | 549 |
| 25 m behind | 2,971 | 433 | 395 | 291 | 496 |
| 25 m ahead | 2,971 | 498 | 454 | 408 | 700 |
| 25 m left | 2,971 | 2,971 | 2,953 | 2,899 | 3,016 |
| 25 m right | 2,971 | 2,971 | 2,953 | 2,899 | 3,016 |

Each row starts with 5,280 scheduled replays. Across the wider interval, 3,427 retained complete support at every offset, of which 2,899 retained a quiet control. A possible event occurs at one or more offsets. The 700 possible forward events need not occur at a single alignment. Conversely, for a persistent event, some window must warn at every offset, but the window need not always be the same. In one of the 436 persistent control cases the warning moved between windows. Persistent control warnings show why stability alone cannot establish cause.

Replaying a stream whose simulated positions were actually sampled 100 ms earlier, with the original age estimate unchanged, yielded 394 nominal forward events. Of these, 346 persisted over the wider interval. This is a separate simulation condition. Changing the query time leaves the reports fixed within each condition.

## Why testing the endpoints can fail

With 30 Hz exposures and the simulated 25 ms delay grid, a clock of 240 ticks/s represents frame times in multiples of eight and nominal requests in multiples of six. Nearest-exposure ties, the 50 ms tolerance boundary and the opening lock boundary all occur at even offset ticks. Testing each integer tick therefore includes every breakpoint and an interior representative between successive breakpoints. Ties favor the earlier exposure. This argument depends on the simulated schedule. Field timestamps require their own breakpoints.

Checking just the two wider endpoints and zero would have classified two additional forward encounters and eleven additional rightward encounters as persistent. It would also have missed one possible forward event. At the individual window level, 772 of 920 nominal forward events persisted and 1,337 were possible across 15,840 scheduled windows. These counts apply to fixed disjoint windows. The [first response after a change](PROJECTION_ONSET.md) uses overlapping windows.

## Dependence and reproduction

The 408 persistent forward events represent 7.73% of scheduled replays. Averaging the nine passage fractions equally gave 9.28%. Omitting one passage at a time gave 7.45–10.42%, and omitting one aircraft seed at a time gave 5.74–11.73%. These are sensitivity ranges. The 55 recordings cover 11 camera configurations and five skies. The 96 delivery and error histories per recording repeat these development passages. They cannot establish precision on new flights.

In the CSV, losses from nominal events are counted in order of lost support, a control response, then loss of the shifted warning. The `stable`, `lost`, `false` and `missed` summaries use scheduled denominators. The last two measure errors from using three sample times. The `equal_pp` fields measure percentage points relative to zero. Retain the timing interval and every missing outcome in a [rooftop evaluation](ROOFTOP_VALIDATION.md).

```powershell
python -B -m unittest airwatch.test_projection_interval
python -B -m airwatch.projection_interval_study Results/projection-retiming.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/projection-interval.sqlite Results/projection_interval.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The archive builder requires the three private parent archives, compatible software, unused output paths and a future UTC cutoff. It retains exposure choices, missing reasons, residual vectors, masks and decisions. It checked the full narrower interval against the earlier archive. A separate reconstruction of the simulated timing and losses, exposure choices, projection and scoring checked all 11,721,600 window decisions including unavailable outcomes across offsets, streams and profiles, and all 5,600 aggregate fields.
