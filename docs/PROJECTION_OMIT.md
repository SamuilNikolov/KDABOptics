# Losing one calibration aircraft

The simulated monitor inferred a common 500 ms nominal report age from turns by aircraft other than the target. We repeated the calibration after omitting each of the four other aircraft in turn. **Of 1,920 omissions, 72 left fewer than three contributors.** On the same 1,848 comparisons with a correction under both rules, mean absolute error rose from 53.03 to 62.01 ms. Mean signed error stayed at −14.18 ms by construction.

[Calibration inputs](PROJECTION_CLOCK_AUDIT.md) · [Histogram](metrics/projection_omit.csv) · [Calculation](../airwatch/projection_omit.py) · [Checks](../airwatch/test_projection_omit.py)

## Which comparisons are paired?

We kept the original turn choices, the average over available turns per aircraft and the minimum of three contributors. The target's own turns were excluded before each omission. No target position entered the calibration. Each of five target exclusions had 96 combinations of simulated observations and report histories. The four omissions for a given combination reuse the same data. The pools for different targets also overlap.

* For 456 original corrections, all four aircraft contributed. Each of the 1,824 omissions left three contributors.
* The remaining 24 corrections had three contributors. Omitting the aircraft that already lacked an estimate left each of these 24 corrections unchanged. The other 72 omissions supplied no correction.
* If only the loss of an active contributor is of interest, 1,824 of 1,896 omissions remained usable. Removing the 24 omissions of already missing contributors gives the last two rows below.

| Population | Comparisons | Mean error (ms) | Mean absolute error (ms) | RMS error (ms) | Within 25 ms | Within 100 ms |
|---|---:|---:|---:|---:|---:|---:|
| Original correction, counted once | 480 | −10.99 | 53.70 | 66.76 | 166 | 454 |
| Original, weighted by usable omissions | 1,848 | −14.18 | 53.03 | 65.93 | 646 | 1,750 |
| After omission, same comparisons | 1,848 | −14.18 | 62.01 | 82.51 | 666 | 1,732 |
| Original, active omissions only | 1,824 | −15.30 | 52.80 | 65.63 | 640 | 1,728 |
| After active omission, same comparisons | 1,824 | −15.30 | 61.90 | 82.47 | 660 | 1,710 |

Error is estimated age minus 500 ms. The nominal age is known in simulation. It excludes the separate jitter of an individual report. The change in signed mean between the first two rows is entirely due to weighting. The counts measure repeated calculations on simulated inputs. No sampling interval for independent aircraft follows from them.

## Why the mean stays fixed

Write the ordered aircraft estimates as $a\leq b\leq c\leq d$ in milliseconds. The original median is $m=(b+c)/2$. Each of $b$ and $c$ is the median twice after the four omissions. With $e=m-500$ and $h=(c-b)/2$, the errors are therefore $e-h$ twice and $e+h$ twice. This gives

$$
\overline{e_{\rm omit}}=e,\qquad
\overline{|e_{\rm omit}|}=\max(|e|,h),\qquad
\overline{e_{\rm omit}^2}=e^2+h^2.
$$

These identities apply to equally weighted omissions within a complete pool. A particular omission may improve or worsen the estimate. The 24 usable omissions from incomplete pools leave the error unchanged.

Of 456 complete pools, 126 had equal middle estimates. The other 330 gave 1,320 changes. For 33 pools the correction moved by at least 100 ms in either direction. Only 62 pools had middle estimates strictly on opposite sides of 500 ms. These account for the entire increase in mean absolute error. Across paired omissions, 538 errors decreased in magnitude and 778 increased. In four cases the sign reversed at equal magnitude. More estimates fell within 25 ms even though fewer fell within 100 ms.

The symmetry depends on enumerating all omissions. It need not hold if one particular aircraft is consistently missing. Neither the 25 ms grid of the original median nor this omission experiment establishes camera timestamp accuracy.

## Reproduction

~~~text
python -B -S -m airwatch.projection_omit
python -B -S -m unittest airwatch.test_projection_omit
~~~

Each aggregate cell gives the number of contributors, signed original error, half the middle gap and number of corrections. A three-contributor cell uses zero for the gap because its only usable omission is unchanged. The public calculation checks the [original stage counts](metrics/projection_donor.csv) and [timing errors](metrics/projection_clock_audit.csv), then reconstructs the alternative errors. The tests enumerate missing observations, ties and all combinations of a small discrete grid.

The optional private command below requires NumPy and the original turn, lag-motion and lag-pool archives. It rebuilds the choices from the stored optical fits and reports, checks each original donor set and median, compares actual omissions to the identities above and verifies the aggregate histogram. It prints no individual observations.

~~~text
python -B -m airwatch.projection_omit --archives ARCHIVE_DIRECTORY
~~~
