# Can a measurement of report age distinguish a shift from a delay?

A delayed position and a rearward displacement produce nearly the same projected position in these simulations. Suppose a second source measures the additional age of each received position. If the probability of calling a delay a displacement is limited to 5%, how often would this measurement identify a displacement?

For twelve scheduled updates and a timing error with standard deviation 100 ms per report, the calculated probability was **93.32% with independent errors and 25.95% with one common offset**. With half the error variance shared it was 38.34%. These probabilities describe the hypothetical timing measurement alone. No camera, receiver or field recording supplied that measurement.

[Analysis plan](PROJECTION_AGE_DECISION_PLAN.md) · [Receipt counts](metrics/projection_age_counts.csv) · [All conditions](metrics/projection_age_decision.csv) · [Calculation](../airwatch/projection_age_decision.py) · [Tests](../airwatch/test_projection_age_decision.py)

## Two explanations for the same apparent motion

We retained the two alternatives in [Table V](PROJECTION_TIME_INFORMATION.md). Under delay, a report represents the position $h=100$ ms earlier than expected. Under displacement, the aircraft's reported position moves rearward by $h$ times its horizontal velocity and the time is unchanged. The reported height is unchanged in the second case. The timing source must measure the excess age independently of the coordinates under test. Recording arrival times alone cannot provide this information.

The true additional age is $h$ under delay and zero under displacement. Denote the mean measured additional age by $\bar A$. Given $n>0$ received reports, its standard deviation is

$$
s_n=s_t\sqrt{c+(1-c)/n},
$$

where $s_t$ is the per-report standard deviation and $c$ is the fraction of variance common to all observations in a sequence. Both error terms are independent, zero-mean Gaussian variables. The common term varies across hypothetical sequences. A persistent unknown bias is outside this model.

Let $z=\Phi^{-1}(0.95)$. Declare displacement when $\bar A<h-zs_n$. Under delay the standardized boundary is $-z$, giving probability 0.05 of declaring displacement at every positive $n$. Under displacement the probability of the same declaration is

$$
P_n=\Phi(h/s_n-z).
$$

For example, if all error is common and $s_t=100$ ms, the cutoff is about $-64.5$ ms. A measurement can be negative because it estimates *excess* age relative to a nominal epoch. Even a measured excess age of zero fails to cross that boundary. The timing measurement provides no evidence about the direction, size or cause of a displacement outside the two specified alternatives.

## Accounting for lost reports

The [simulation](PROJECTION_IDEAL.md) supplied 96 schedules per passage on nine passages. We used the original 8,744 received positions among 10,368 scheduled updates at 1 Hz. Each twelve-update schedule contributes three disjoint four-update intervals. There are 864 long sequences and 2,592 short ones. They reuse observations. No image, warning or position filter was applied.

Let $m_n$ count sequences with $n$ receipts, and $M=\sum_n m_n$. The probability per scheduled sequence is $\sum_{n>0}m_n P_n/M$. For the conditional probability, replace $M$ by $M-m_0$. An empty interval produces no declaration. The three empty short intervals therefore reduce the scheduled false declaration probability to 4.994%. All twelve-update sequences had at least one report.

The first two probability columns below use $s_t=100$ ms. The last column gives the largest marginal standard deviation for which the scheduled probability reaches 90%, holding the error law and loss schedules fixed.

| Scheduled updates | Shared fraction | Correct given a receipt | Correct per schedule | SD at 90% (ms) |
|---:|---:|---:|---:|---:|
| 4 | 0 | 57.07% | 57.01% | 60.52 |
| 4 | 0.5 | 34.10% | 34.06% | 42.00 |
| 4 | 1 | 25.95% | 25.92% | 34.10 |
| 12 | 0 | 93.32% | 93.32% | 107.69 |
| 12 | 0.5 | 38.34% | 38.34% | 46.07 |
| 12 | 1 | 25.95% | 25.95% | 34.17 |

Here “correct” means declaring displacement when the displacement alternative holds. At $c=1$ the conditional probability is identical at both horizons. The slight difference per schedule comes entirely from the three empty intervals. For $c=0$ the additional reports reduce the error of the mean, and the change from four to twelve scheduled updates is appreciable. Even indefinitely many reports cannot bring the mean's standard deviation below $s_t\sqrt c$. At 90% power with a 5% false declaration probability, the corresponding conditional limit for $s_n$ is $100/[\Phi^{-1}(0.95)+\Phi^{-1}(0.90)]$, about 34.17 ms.

The [covariance sensitivity calculation](PROJECTION_AGE_CALIBRATION.md) asks what happens when the assumed and actual common fractions differ. Using an independence cutoff for a shared offset raised the conditional probability of declaring displacement under delay from 5% to 30.16% over twelve scheduled reports.

## Interpretation for the rooftop study

The [equal-prior calculation](PROJECTION_TIME_INFORMATION.md) gives half credit on an empty interval and uses a midpoint cutoff for timing alone. It asks for the average probability of a correct choice across both explanations. Here the probability of mistaking a delay for a displacement is fixed conditional on each receipt count. The reported power concerns only the displacement alternative. Its 5% constraint is distinct from the rate of warnings on unshifted controls in Section VI-B.

These calculations assume a specific added delay and a calibrated, independent source of age information. They do not address a correct report, missing optical association or unmodeled timing biases. The [proposed rooftop procedure](ROOFTOP_EPOCH.md) uses bounded errors and requires an independent source for the represented time. Its 25 ms camera allowance is an exposure tolerance. It cannot be substituted for $s_t$. A disagreement by itself cannot establish spoofing.

An accurately logged timestamp can still be insensitive to the delay of interest. For example, an update prepared at its usual time could contain an older position. If the measured timing variable has the same distribution in both cases, every timing-only decision region has equal probability in the two cases. Its power then equals its probability of mistaking delay for displacement. This equality alone gives no assurance that either probability is 5%.

## Reproduction

Run the following from the repository root with the Python standard library.

~~~powershell
python -B -S -m airwatch.projection_age_decision
python -B -S -m unittest airwatch.test_projection_age_decision
~~~

The calculation first reproduces the 60 timing-only probabilities in the earlier [aggregate data](metrics/projection_time_information.csv). It then prints the 30 rows in the new table. The standard deviation limit is found by bisection on the scheduled probability. The tests cover the limits of shared and independent noise, inversion, abstentions, the published table and altered receipt frequencies.

With the private archive, the optional argument `--counts-from PATH` regenerates only the two receipt histograms. A separate calculation used each stored mask to sum covariance entries for the mean and integrated the standard normal density numerically. It agreed within $10^{-8}$ percentage points on all 90 scheduled probabilities (declarations under both alternatives and the midpoint comparison) and on the 90% target at the reported CSV limits. The calculations integrate the assumed error law. The percentages are neither observed hardware performance nor confidence bounds for future traffic.
