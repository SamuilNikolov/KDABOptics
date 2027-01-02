# When a nominal 5% timing test exceeds its error limit

The timing rule in [Section V-J](../paper/sections/results.tex) uses the assumed clock covariance to set its cutoff. If it assumes independent errors but all reports share one offset, it calls a delay a rearward displacement in **30.16% of cases** over twelve scheduled reports. With four scheduled reports the probability is **18.18%** among nonempty intervals. Here an incorrect assumption makes the longer observation more prone to false declarations.

[Analysis plan](PROJECTION_AGE_CALIBRATION_PLAN.md) · [Receipt counts](metrics/projection_age_counts.csv) · [All 90 conditions](metrics/projection_age_calibration.csv) · [Calculation](../airwatch/projection_age_calibration.py) · [Tests](../airwatch/test_projection_age_calibration.py)

## What changes

The two hypotheses are an additional 100 ms of report age and a rearward shift proportional to horizontal speed with no additional age. As in the [original calculation](PROJECTION_AGE_DECISION.md), a hypothetical observation measures the additional age independently of the reported coordinates. No camera decision or position enters this test. The age measurement has the correct marginal standard deviation $s_t$ under either hypothesis. Only the fraction of variance common to successive reports can differ from the assumed value.

For $n>0$ received reports, write $a$ for the assumed fraction and $c$ for the actual fraction. Define

$$
s_n(x)=s_t\sqrt{x+(1-x)/n}, \qquad z=\Phi^{-1}(0.95).
$$

For delay $h$, the rule declares displacement when mean measured additional age falls below $h-zs_n(a)$. Under delay that mean is Gaussian with expectation $h$. Under displacement it has expectation zero. Both have standard deviation $s_n(c)$. The probabilities of declaring displacement are therefore

$$
P_{\rm false}=\Phi\left(-z\frac{s_n(a)}{s_n(c)}\right),\qquad
P_{\rm power}=\Phi\left(\frac{h-zs_n(a)}{s_n(c)}\right).
$$

When $n=1$ the variance split is immaterial. For $n>1$, underestimating the common fraction makes the first probability exceed 5%. The ratio is independent of the per-report standard deviation as long as that standard deviation is specified correctly. Power depends on it. If $a=0$ and $c=1$, the false declaration probability is $\Phi(-z/\sqrt n)$ and approaches one half as more reports arrive. Each additional report carries the same error while the rule assumes that averaging makes the mean more precise.

## Results at 100 ms marginal standard deviation

The probabilities below condition on at least one receipt. We used the original 864 twelve-update schedules and their 2,592 four-update intervals at 1 Hz. Three short intervals and no long sequences were empty. The CSV also gives the rates per scheduled sequence, counting empty sequences as no declaration. The rows use the same receipt histories throughout.

| Scheduled | Assumed fraction | Actual fraction | False under delay | Power under displacement |
|---:|---:|---:|---:|---:|
| 4 | 0 | 0 | 5.00% | 57.07% |
| 4 | 0 | 0.5 | 13.16% | 54.32% |
| 4 | 0 | 1 | 18.18% | 53.31% |
| 4 | 0.5 | 0 | 0.91% | 27.46% |
| 4 | 0.5 | 0.5 | 5.00% | 34.10% |
| 4 | 0.5 | 1 | 9.14% | 36.93% |
| 4 | 1 | 0 | 0.29% | 12.19% |
| 4 | 1 | 0.5 | 2.14% | 21.31% |
| 4 | 1 | 1 | 5.00% | 25.95% |
| 12 | 0 | 0 | 5.00% | 93.32% |
| 12 | 0 | 0.5 | 24.18% | 74.10% |
| 12 | 0 | 1 | 30.16% | 68.42% |
| 12 | 0.5 | 0 | 0.01% | 24.29% |
| 12 | 0.5 | 0.5 | 5.00% | 38.34% |
| 12 | 0.5 | 1 | 11.12% | 41.29% |
| 12 | 1 | 0 | <0.001% | 2.12% |
| 12 | 1 | 0.5 | 1.33% | 19.23% |
| 12 | 1 | 1 | 5.00% | 25.95% |

Over twelve scheduled reports with a common offset, using the independence cutoff yields 68.42% power. This apparent gain over 25.95% with the correct cutoff comes with a sixfold increase in false declarations. Conversely, setting the cutoff for a common offset controls the false declaration probability for all fractions in this model. If the true errors are independent, that choice reduces power from 93.32% to 2.12%. The conservative cutoff is about −64.5 ms. Averaging independent errors concentrates the measurement close to zero under displacement, leaving little probability below that cutoff.

## Relevance to field work

A [record of shared clock dependencies](ROOFTOP_SOURCES.md) identifies possible common errors. It cannot supply their variance. Repeated timestamps within a single run may reveal short-term variation while hiding an offset common to that run. Calibration would require a separate reference and repeated sessions spanning the conditions in which the equipment will be used. No field value of either variance component is assumed here. The probability of calling a delay a displacement is separate from the rate of warnings on unshifted optical controls. Neither identifies the cause of an observed discrepancy.

## Reproduction

~~~powershell
python -B -S -m airwatch.projection_age_calibration
python -B -S -m unittest airwatch.test_projection_age_calibration
~~~

The calculation first checks every correctly specified condition against the earlier results. The tests evaluate the cutoff on the sum of measurements using all entries of the covariance matrix. A separate numerical integration over the original receipt masks reproduced all 360 probabilities in the CSV within $10^{-8}$ percentage points. The public calculation requires the two receipt histograms and the earlier aggregate reference results. No individual update or recording is required.
