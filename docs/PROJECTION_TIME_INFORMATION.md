# Which part of the timestamp error repeats?

**For a 100 ms delay and a timing measurement with 100 ms standard deviation, the calculated probability of a correct choice was 94.29% with independent errors and 69.16% with a common clock offset.** Both calculations used twelve scheduled reports and retained the original losses. The timing measurement is hypothetical. It supplies the time represented by the position independently of the position itself. Merely recording when a message or video frame arrived would not supply this information.

[Plan](PROJECTION_TIME_INFORMATION_PLAN.md) · [Aggregate data](metrics/projection_time_information.csv) · [Calculation](../airwatch/projection_time_information.py) · [Replay](../airwatch/projection_time_information_study.py) · [Tests](../airwatch/test_projection_time_information.py)

## What the observer receives

The [position-only experiment](PROJECTION_IDEAL.md) gave the observer the complete trajectory, the common nominal epochs including the simulated jitter and the Gaussian position error law. It had to decide which of two equally likely explanations produced a single sequence of received positions. One sampled the trajectory an additional $h$ seconds earlier. The other moved the reported position rearward by $h$ times the instantaneous horizontal speed at its original epoch. The commanded horizontal shift preserved the original height. With $h=0.1$ s, the probability of choosing correctly from the positions alone was 50.56% over twelve scheduled reports.

Here each received report also supplies an estimate of its additional age. This estimate has mean $h$ under the first explanation and zero under the second. Its error has a common offset plus a separate fluctuation for each update. Both terms have zero-mean Gaussian distributions and are independent of one another and of the position errors. The offset is common within one sequence and varies across hypothetical repetitions. A persistent unknown bias outside this distribution would require a different analysis.

## Why repeated timestamps can add little

Write $s$ for the standard deviation of one age measurement and $c$ for the fraction of variance common to all measurements. For $n>0$ received reports, the mean age estimate has variance

$$
V=s^2\left(c+\frac{1-c}{n}\right).
$$

The common term enters the mean once while the independent fluctuations average down. The deviations about the mean have the same distribution in both models and carry no further information. If $c=1$, all measurements share a single offset. Under the assumed independence from position error, squared separation becomes $D^2=D_p^2+h^2/V$, where $D_p$ is the position separation after whitening and $s$ and $h$ use the same units. We evaluated $\Phi(D/2)$ as in the [binary calculation](PROJECTION_IDEAL.md). We set $D_p=0$ for timing alone. A sequence with no received report gives chance performance.

## The gain comes from measuring age

| Scheduled reports | Common fraction of variance | Positions only, % | Timing only, % | Combined, % |
|---:|---:|---:|---:|---:|
| 4 | 0 | 50.246 | 81.751 | 81.753 |
| 4 | 0.5 | 50.246 | 73.117 | 73.120 |
| 4 | 1 | 50.246 | 69.124 | 69.127 |
| 12 | 0 | 50.560 | 94.291 | 94.292 |
| 12 | 0.5 | 50.560 | 74.988 | 74.994 |
| 12 | 1 | 50.560 | 69.146 | 69.156 |

Each row uses $h=s=100$ ms. Timing alone came within 0.011 percentage points of the combined result in every row. The additional information was supplied explicitly. These values do not measure an ability to estimate latency from images.

For twelve scheduled reports, varying the marginal standard deviation while holding the additional age at 100 ms gave the following combined probabilities.

| Standard deviation | Independent, % | Half shared, % | Fully shared, % |
|---:|---:|---:|---:|
| 25 ms | >99.99 | 99.65 | 97.73 |
| 50 ms | 99.91 | 91.12 | 84.14 |
| 100 ms | 94.29 | 74.99 | 69.16 |
| 200 ms | 78.61 | 63.21 | 59.89 |
| 500 ms | 62.47 | 55.40 | 54.04 |

The calculation used 96 schedules on each of nine passages, or 864 twelve-report sequences and 2,592 four-report sequences. We retained 8,744 received positions. Three short sequences were empty. At $h=s=100$ ms with twelve scheduled reports, omitting one passage gave 94.282–94.309% with independent timing errors and 69.154–69.157% with a common offset. Omitting one aircraft seed gave 94.273–94.326% and 69.153–69.159%. The narrow ranges reflect the prescribed measurement law and similar packet counts. They do not express confidence in a device or coverage on new flights.

## Consequences for field recording

The [rooftop protocol](ROOFTOP_VALIDATION.md) separates exposure, position and receipt times. Preserve a documented source for each time and identify any clock shared across updates or devices. A timing error common to an entire sequence can leave the relative spacing of updates unchanged. Checking the spacing alone would miss this error. Keep uncertainty in the represented time explicit when no independent evidence bounds it. The proposed 25 ms camera budget is an absolute tolerance on the exposure side, distinct from the modeled standard deviation of a report timestamp.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_time_information
python -B -m airwatch.projection_time_information_study Results/ideal.sqlite Results/time-information.sqlite Results/projection_time_information.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay uses the private position study and fresh destinations. It checks every position-only probability, stores the count of received reports, timing separation and both error probabilities for every sequence, and preserves the source link to the original receipt masks. An independent calculation formed the timing covariance for each number of receipts, used its pseudoinverse for the singular case and integrated the Gaussian tails by quadrature. It recovered 103,680 timing separations and pairs of error probabilities, and all 3,000 fields across 60 aggregate rows. Maximum absolute differences were below 0.000000001.

The public rows include the 500 ms comparison. The `gain_pp` columns measure improvement over positions alone. The `shared_cost_pp` columns measure the decrease relative to independent timing at fixed marginal variance. The two error columns are probabilities before percentage rounding.
