# Why the number of views per passage matters

**Each of the nine simulated passages produced more new warnings for a 25 m rightward shift than for a 25 m forward shift.** This ordering persisted in all 64 sets of replacement target reports. The size of the difference depended on how much weight each passage received. Most of the change arose because the two weighting schemes gave different proportions of usable, initially quiet windows.

[Plan](PROJECTION_MIX_PLAN.md) · [Results](metrics/projection_mix.csv) · [Calculation](../airwatch/projection_mix.py) · [Archive builder](../airwatch/projection_mix_study.py) · [Tests](../airwatch/test_projection_mix.py)

## What changes with the weights?

The original panel had 15,840 scheduled windows. Of these, 4,738 were unavailable and 756 warned without any displacement. Among the remaining 10,346, both shifts triggered a warning in 920 windows and only the rightward shift did so in 9,426. At 25 m both shifts retained all contributing reports. The same membership check held throughout the [repeat simulations](PROJECTION_REPEATS.md).

Pooling gives each scheduled window the same weight. A passage with more recordings then contributes more. With equal passage weights, each of the nine passages contributes one ninth of the total regardless of the number of recordings. Define $U$ as the usable fraction of scheduled windows, $B$ as the fraction of scheduled windows warning without displacement, and $Q=U-B$ as the fraction usable and quiet. Write $D$ for the excess of new rightward over new forward warnings per scheduled window. On quiet controls the corresponding difference is $H=D/Q$. For equal passage weights, take this ratio after averaging the scheduled fractions.

| Original reports | Pooled | Equal passage weights |
|---|---:|---:|
| Usable, % of scheduled | 70.09 | 63.91 |
| Control warnings, % of scheduled | 4.77 | 5.55 |
| Usable and quiet, % of scheduled | 65.32 | 58.36 |
| Difference per quiet window, percentage points | 91.11 | 88.09 |
| Difference per scheduled window, percentage points | 59.51 | 51.41 |

Omitting all recordings from one passage at a time gave a range of **50.98 to 64.65 points** for the pooled difference. The equal-weight difference ranged from **45.60 to 56.82 points**. All nine passages contained quiet controls. These ranges show sensitivity to the sampled passages, without assigning a probability to a new flight.

## Accounting for the difference

For a quantity $X$, let $\Delta X=X_{\rm pooled}-X_{\rm equal}$ and $\bar X=(X_{\rm pooled}+X_{\rm equal})/2$. Working in fractions before converting to percentage points gives

$$
\Delta D = \underbrace{(\Delta U-\Delta B)\bar H}_{\text{availability of quiet controls}} +
           \underbrace{\bar Q\,\Delta H}_{\text{response on quiet controls}} .
$$

This symmetric identity averages the two orders in which the quiet fraction and conditional difference can change. It describes the summaries on these observations. It cannot isolate effects of weather, aircraft or viewing angle.

| Contribution in percentage points | Original | Repeat mean | Repeat SD |
|---|---:|---:|---:|
| Usable fraction | 5.537 | 5.515 | 0.068 |
| Unshifted warnings | 0.694 | 0.786 | 0.055 |
| **Quiet controls, subtotal** | **6.232** | **6.301** | **0.092** |
| Conditional response | 1.868 | 2.034 | 0.111 |
| **Pooled minus equal** | **8.099** | **8.335** | **0.119** |

Each row was calculated within a panel before taking the mean and sample standard deviation over the 64 new panels. The difference of the rounded means in the plan is 8.34 points. The mean paired difference before rounding is 8.33473 points. With an additional 100 ms of hidden delay, the average difference was 8.103 points, of which 6.468 came from quiet controls and 1.635 from the conditional response. The images and reference delay estimates remained fixed.

## Verification

An independent calculation checked 2,059,200 matched sets of three window decisions and 7,150 recording, repeat and age combinations against the stored seeds. It used rational weights and the two orders of substitution to verify all 492 summary values. The public tests reconcile the directional estimates with the [original repeat table](metrics/projection_repeats.csv).

~~~powershell
python -B -m unittest airwatch.test_projection_mix
python -B -m airwatch.projection_mix_study Results/projection-repeats.sqlite Results/projection-mix.sqlite Results/projection_mix.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires the private repeat archive, fresh output paths and a future UTC cutoff. The joint cells, passage links and seeds remain private. Rows beginning with "count" are window counts. Rates labelled "pct" use all scheduled windows. Differences labelled "pp" are percentage points per scheduled window except for the two conditional differences per quiet window. Omission rows use the retained passages and their remaining schedules. The scheduled and passage columns always identify the full panel. The repeat extrema exclude the original target reports.
