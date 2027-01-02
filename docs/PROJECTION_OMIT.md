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

## Effect on the optical comparison

We applied the four omissions to each of the 15,840 original simulated windows. This produces 63,360 comparisons, with **four copies of the original outcome per window**. A change in the correction can change which exposure is closest to the requested time. We kept each track, report stream, loss pattern, calibration and warning threshold fixed. We withheld a comparison when fewer than three calibration aircraft remained. We did not substitute a nominal age. All imposed shifts below are 25 m.

The 72 missing corrections corresponded to 2,700 scheduled window comparisons because each estimate applied to every recording of its target at that draw index. Of these, 747 were already unusable. Among the 1,953 newly unavailable comparisons were 171 control warnings and 168 forward gains. With a correction still available, the new exposure choice removed another 48 usable comparisons and restored 24.

| Support across corrections | Comparisons | Control warnings before | After | Forward gains before | After |
|---|---:|---:|---:|---:|---:|
| Neither usable | 18,928 | — | — | — | — |
| Usable only before omission | 2,001 | 173 | — | 168 | — |
| Usable only after omission | 24 | — | 2 | — | 4 |
| Both usable on different reports | 490 | 78 | 80 | 8 | 0 |
| Same reports, different frames | 28,506 | 1,832 | 1,850 | 2,410 | 2,434 |
| Same reports and frames | 13,411 | 941 | 941 | 1,094 | 1,094 |
| **Scheduled** | **63,360** | **3,024** | **2,873** | **3,680** | **3,532** |

The usable count fell from 44,408 to 42,431. The decline of 148 forward gains on the schedule combines 168 lost with coverage, four recovered, eight fewer on changed report subsets and 24 more on identical reports. Rightward gains fell from 41,384 to 39,558. Every usable rightward shift warned, so the count of rightward gains equaled the number of quiet controls under each rule.

Of 41,917 comparisons on identical reports, 39,082 had quiet controls under both corrections. The forward count increased from 3,470 to 3,496 in this subset, with 234 appearances and 208 disappearances. Under the original gain definition the control needs to be quiet only for its own rule. That explains why the change on identical reports is 24 while the change on common quiet controls is 26. The increase among matched quiet controls does not imply improved detection on the original schedule.

The [aggregate transition counts](metrics/projection_omit_windows.csv) group the corrections as shorter, longer, unchanged or missing. A shorter age requests a later image. The three letters give the control, forward and rightward decisions in order. W means a warning, Q means quiet, and three dashes indicate an unavailable comparison. Each condition used the same report subset for all three decisions. The [calculation](../airwatch/projection_omit_windows.py) verifies the archived original exposure indices, report masks and two-component mean residuals before applying omissions. The [tests](../airwatch/test_projection_omit_windows.py) separate availability, report membership, frame selection and warning transitions.

~~~text
python -B -S -m airwatch.projection_omit_windows
python -B -S -m unittest airwatch.test_projection_omit_windows
python -B -m airwatch.projection_omit_windows --archives ARCHIVE_DIRECTORY
~~~

The last command requires the original simulation environment and all five [timing archives](PROJECTION_CLOCK_AUDIT.md#reproduction). All 63,360 comparisons reuse the nine simulated development passages. They describe the effects of the specified omissions under a shared nominal delay.

## Which warnings persisted under every omission?

We counted each of the 15,840 original windows once. A persistent new warning required all four omissions to yield a correction, at least two pairs and identical report membership across the original and revised comparisons. Exposures could change. Every control had to remain quiet and every shifted comparison had to warn. For an original control warning we tested whether it continued to warn on the same reports.

| First reason the original event did not persist, or final outcome | Control warning | New warning, 25 m forward | New warning, 25 m right |
|---|---:|---:|---:|
| Missing correction | 57 | 56 | 594 |
| Too few pairs | 1 | 0 | 23 |
| Different reports | 36 | 2 | 168 |
| Control acquired a warning | — | 17 | 31 |
| Tested score fell below five | 22 | 104 | 0 |
| **Persisted** | **640** | **741** | **9,530** |
| Original events | 756 | 920 | 10,346 |

When several conditions failed we counted only the first row that applied. The missing correction row concerns windows with three original contributors. At least one omission left only two contributors. The rightward warning persisted in every comparison with common membership and quiet controls throughout. The losses in that column therefore arose from timing availability, report membership or control warnings.

**Of 10,223 windows with the same reports throughout, 9,530 had quiet controls throughout.** Within these 9,530, the original correction gave 845 forward warnings. Choosing the smaller of the two possible remaining medians gave 741 and choosing the larger gave 956. Both choices gave 9,530 rightward warnings. For equal middle estimates the three corrections coincide. The smaller age requests a later image. This ordering of the counts is specific to the simulated motion and residuals. The lower and upper values summarize all omissions within each draw. They do not designate a particular aircraft or bound other age errors.

[Joint outcomes](metrics/projection_omit_all.csv) · [Independent replay](../airwatch/projection_omit_all.py) · [Checks](../airwatch/test_projection_omit_all.py)

The joint table distinguishes three contributors, four with equal middle estimates and four with unequal middle estimates. For three contributors the lower and upper entries copy the original as placeholders. On expansion, one omission retains the original outcome and three have no correction. Equal middle estimates give four unchanged comparisons. Unequal estimates give each endpoint twice. Expanding the 53 joint rows recovers the 51 paired rows exactly.

~~~text
python -B -S -m airwatch.projection_omit_all
python -B -S -m unittest airwatch.test_projection_omit_all
python -B -S -m airwatch.projection_omit_all --archives ARCHIVE_DIRECTORY
~~~

The last command reconstructs the aircraft means from the stored turn choices, matches exposures with integer ticks at 120 Hz and uses direct pinhole projection. It uses four private archives from the [timing audit](PROJECTION_CLOCK_AUDIT.md#reproduction), excluding lag-pool. This second calculation reproduces the original exposure indices and all paired transition counts independently of the numerical projection and nearest-frame routines. It reuses the same simulated measurements.

## Does better timing imply more warnings?

The larger age correction requests an earlier image. Across the 9,530 windows with identical reports and quiet controls throughout, **all 215 disagreements between the two remaining medians were forward warnings at the larger correction only**. More warnings need not mean better alignment. We examined which correction was closer to two timing references after making the optical decisions.

1. For nominal age we compared absolute errors relative to 500 ms. For distinct endpoints $m-h$ and $m+h$, the lower endpoint is closer if $m>500$ ms, the upper if $m<500$ ms. At $m=500$ ms the errors are equal.
2. For the actual simulated epochs we compared the mean absolute time difference between the selected exposures and the positions they were used to check. For a common set $I$ of reports the error in seconds was
   $$
   E=\frac{1}{|I|}\sum_{i\in I}\left|t_{e,i}-(t_i-0.5+j_i)\right|,
   $$
   where $j_i$ is the signed jitter of the position epoch. The two corrections share the same $I$ and $j_i$. Exposure times can differ. The calculation treats differences within $10^{-10}$ s as ties.

The original and both alternative corrections had identical report membership in 10,223 windows. Of these, 2,595 used coincident endpoints and 7,628 used distinct endpoints. The latter split as follows. In 167 windows the two references strictly preferred opposite endpoints.

| Closer to 500 ms | Lower gives smaller exposure error | Equal exposure errors | Upper gives smaller exposure error |
|---|---:|---:|---:|
| Lower | 2,512 | 0 | 3 |
| Equal | 299 | 0 | 118 |
| Upper | 164 | 31 | 4,501 |

The following counts compare the endpoints only where one was strictly closer by the indicated reference. Controls use all matched windows in that comparison. For a forward shift of 25 m we additionally require quiet controls under both endpoints and the original median. Each row uses its own denominator.

| Reference and condition | Compared | Warned at closer | Warned at farther | Closer only | Farther only |
|---|---:|---:|---:|---:|---:|
| Nominal, control | 7,211 | 451 | 472 | 16 | 37 |
| Nominal, forward | 6,723 | 600 | 538 | 126 | 64 |
| Exposure, control | 7,597 | 471 | 492 | 16 | 37 |
| Exposure, forward | 7,089 | 643 | 606 | 126 | 89 |

For the 215 differing forward decisions, the larger correction was closer to 500 ms in 126 cases, farther in 64 and tied in 25. It reduced the actual mean absolute exposure error in 126 cases and increased it in 89. No exposure tie affected a forward decision on common quiet windows. Thus in 89 cases the warning occurred only with the less accurate alignment. Comparing 643 to 606 alone conceals these reversals.

These are retrospective comparisons. The monitor never chose an exposure by its proximity to the actual position epoch. The nominal age was common to all targets by design, and the same nine passages and their repeated histories supplied both comparisons. The data do not establish which rule a field receiver should use.

[Timing categories](metrics/projection_omit_nearest.csv) · [Calculation](../airwatch/projection_omit_nearest.py) · [Checks](../airwatch/test_projection_omit_nearest.py)

The columns **nominal** and **exposure** name the endpoint with lower error. The label *same* denotes coincident endpoints, *tie* equal errors at distinct endpoints, and *excluded* a missing correction or lack of common support. Dropping these two columns and the rearward decisions and summing the counts reproduces every joint cell. The optional reconstruction also checks the count, mean signed error, mean absolute error and the 25 and 100 ms counts for all 37,823 original exposure matches in the [timing audit](PROJECTION_CLOCK_AUDIT.md). It requires the same four archives as the joint replay.

~~~text
python -B -S -m airwatch.projection_omit_nearest
python -B -S -m unittest airwatch.test_projection_omit_nearest
python -B -S -m airwatch.projection_omit_nearest --archives ARCHIVE_DIRECTORY
~~~

## Reversing the direction of displacement

We repeated the comparison at 25 m behind the aircraft. At the original median, 1,512 of 11,102 usable windows warned. Relative to the 756 control warnings, 809 appeared and 53 cleared, leaving 703 warnings common to both conditions. These counts reproduce Table I before any restriction to the omission subset.

The 9,530 windows below had identical contributing reports and quiet controls under the lower, original and upper corrections. The alternatives changed only the image times. The opposite displacements were applied separately along the simulated horizontal course. At the original correction the forward shift introduced 845 warnings and the rearward shift 744 on this subset.

| Lower and upper decisions | 25 m forward | 25 m behind |
|---|---:|---:|
| Neither warned | 8,574 | 8,700 |
| Lower correction only | 0 | 144 |
| Upper correction only | 215 | 0 |
| Both warned | 741 | 686 |
| **Compared** | **9,530** | **9,530** |

For the 215 forward disagreements, the original correction warned in 104. For the 144 rearward disagreements it warned in 58. All other windows kept the same decision across the three corrections for the corresponding shift. Eleven windows had disagreements under both shifts. Thus 348 distinct windows changed at least one decision.

Of 9,530 windows, 2,410 had coincident endpoints and 31 had distinct endpoints with tied mean absolute exposure errors. On the other 7,089, the endpoint with lower exposure error gave **37 more forward warnings and 52 fewer rearward warnings**. The comparison by nominal age uses a different set, as shown below.

| Definition of closer | Compared | Shift | Closer only | Farther only | Both | Neither |
|---|---:|---|---:|---:|---:|---:|
| Nominal age | 6,723 | Forward | 126 | 64 | 474 | 6,059 |
| Nominal age | 6,723 | Rearward | 33 | 99 | 426 | 6,165 |
| Exposure time | 7,089 | Forward | 126 | 89 | 517 | 6,357 |
| Exposure time | 7,089 | Rearward | 46 | 98 | 441 | 6,504 |

The correction that requested earlier exposures favored forward warnings. Its effect reversed with a rearward shift. Thus even a timing comparison against the actual simulated epochs cannot rank these corrections by counting responses to just one displacement direction. These observations refer to three particular corrections, a fixed threshold and repeated histories of nine passages. They do not imply monotonicity at other corrections or viewing angles.

The [timing categories](metrics/projection_omit_nearest.csv) include a **rear** column with three letters in original, lower and upper order. A dash denotes an unavailable score. For incomplete pools the alternatives copy the original as in the joint table. Dropping this column and summing the counts recovers the earlier timing categories. The [checks](../airwatch/test_projection_omit_nearest.py) verify the original rearward gains and losses against the [paired support](metrics/projection_support.csv) and [threshold counts](metrics/projection_thresholds.csv). The same commands above reproduce both directions.

## How exposure choice enters the warning score

Let $\mathbf r_L$ and $\mathbf r_U$ be the scaled mean residual vectors in (4) for the unshifted reports at the lower and upper age corrections. These use the same reports. Changing the correction changes only the measured image points. Let $\mathbf s$ be the change in the scaled mean of the projected positions when we shift the reports. Each shift leaves exposure selection unchanged, so $\mathbf s$ is common to both corrections. The change in squared score from lower to upper is

$$
\begin{aligned}
D &= \|\mathbf r_U+\mathbf s\|^2-\|\mathbf r_L+\mathbf s\|^2 \\
  &= \underbrace{\|\mathbf r_U\|^2-\|\mathbf r_L\|^2}_{C}
     +\underbrace{2(\mathbf r_U-\mathbf r_L)^\mathsf{T}\mathbf s}_{J}.
\end{aligned}
$$

The control term $C$ is the same for either direction. The interaction $J$ depends on the component of the change in the measured image points along the projected displacement. We projected the forward and rearward shifts separately because perspective need not give opposite vectors of equal length.

Among the 9,530 windows on the same reports with quiet controls throughout, 2,410 had coincident corrections. The table covers the other 7,120 windows. Here *increase* and *decrease* compare squared scores at the larger correction with those at the smaller correction.

| Quantity | 25 m forward | 25 m rearward |
|---|---:|---:|
| Positive interaction | 7,115 | 5 |
| Negative interaction | 5 | 7,115 |
| Score increase | 6,587 | 999 |
| Score decrease | 533 | 6,121 |
| Changed decision | 215 | 144 |
| Of those, control and interaction had opposite signs | 33 | 23 |
| Of those 215 or 144, interaction had greater magnitude | 186 | 123 |

**Threshold crossings were more consistent in direction than score changes.** In all 215 forward crossings the interaction was positive. In all 144 rearward crossings it was negative. The control change opposed it in 33 and 23 crossings, respectively. In those cases the interaction outweighed the control change. In the remaining 182 and 121 crossings the two terms reinforced each other. These are counts of crossings under separate displacements. The 11 windows with both changes contribute to both columns.

The [aggregate signs](metrics/projection_omit_score.csv) record decisions at lower and upper corrections in that order. The [calculation](../airwatch/projection_omit_score.py) treats absolute values at most $10^{-9}$ as zero for the sign analysis, applies the original threshold without rounding and compares the directly computed squared scores with the identity above. The private replay checks that the projected change is common to both corrections. The [public tests](../airwatch/test_projection_omit_score.py) verify the algebra on constructed vectors, reconcile the signs and decision counts, and reject inconsistent comparisons.

~~~text
python -B -S -m airwatch.projection_omit_score
python -B -S -m unittest airwatch.test_projection_omit_score
python -B -S -m airwatch.projection_omit_score --archives ARCHIVE_DIRECTORY
~~~

## Sensitivity to the mix of passages

The endpoint with the smaller mean absolute exposure error produced 37 more forward and 52 fewer rearward warnings. **These pooled directions survived every single passage omission, although individual passages differed.** The nine passages contributed between 124 and 2,048 matched quiet windows each. Two passages supplied 4,011 of the 7,089 windows.

[Frequency counts](metrics/projection_omit_mix.csv) · [Calculation](../airwatch/projection_omit_mix.py) · [Checks](../airwatch/test_projection_omit_mix.py)

For each passage let $s$ count scheduled windows and $n$ count eligible windows. Let $d$ be the number warned only at the closer alignment minus the number warned only at the farther alignment. A positive contrast means more warnings at the closer alignment. Control comparisons require the same reports and strictly different mean absolute exposure errors. Both displacement comparisons additionally require quiet controls throughout. All contrasts below are differences in percentage points.

| Outcome | Eligible | Passages positive / tied / negative | Pooled | Pooled, omit one | Mean by passage | Mean, omit one |
|---|---:|---:|---:|---:|---:|---:|
| Unshifted | 7,597 | 1 / 4 / 4 | −0.28 | −0.37 to −0.13 | −0.38 | −0.45 to −0.19 |
| 25 m forward | 7,089 | 6 / 1 / 2 | +0.52 | +0.14 to +0.72 | +1.15 | +0.59 to +1.59 |
| 25 m rearward | 7,089 | 1 / 0 / 8 | −0.73 | −1.03 to −0.61 | −1.26 | −1.43 to −1.12 |

Pooling computes $\sum d/\sum n$. The passage mean averages the nine ratios $d/n$ with equal weights. A third calculation, $\sum(d/s)/\sum(n/s)$, first gives each passage equal weight on the schedule, then conditions on eligibility, as in the [directional comparison](PROJECTION_MIX.md). This gives −0.36, +0.67 and −0.95 points in row order. It retains more weight for passages with a higher eligible fraction than the simple mean by passage.

The 7,089 windows represent 44.75% of the 15,840 scheduled windows. The mean eligible fraction by passage was 39.22%. The unshifted comparison retained 47.96% overall and 42.93% by passage. A tie in the table denotes equal warning counts, including passages without any discordant decisions. Timing ties were excluded before computing the counts.

Each omission removes all recordings and histories of one target passage from the summary. It leaves the age corrections unchanged. This differs from omitting a calibration aircraft. The ranges measure sensitivity to the observed sample. Reusing the same images and report histories cannot establish performance on independent flights.

~~~text
python -B -S -m airwatch.projection_omit_mix
python -B -S -m unittest airwatch.test_projection_omit_mix
python -B -S -m airwatch.projection_omit_mix --archives ARCHIVE_DIRECTORY
~~~

The frequency table contains counts grouped separately by outcome without identifiers. The checks reconcile the denominators and both discordant counts with the [joint timing categories](metrics/projection_omit_nearest.csv). The optional reconstruction reuses the same four private archives as the joint replay.

## Which correction was closer more often?

**The larger correction gave the closer alignment in 4,328 of 7,089 matched quiet windows (61.05%).** This distinction matters because every forward disagreement occurred in favor of the larger correction. In the 2,761 windows where the smaller correction was closer, the closer alternative gave 89 fewer forward warnings. In the other 4,328 it gave 126 more. The resulting excess of 37 warnings depends on both group sizes and the frequency of disagreement in each group.

We calculated the warning rate at the closer alignment minus the rate at the farther alignment within each group. Write these differences as $D_L$ and $D_U$, according to whether the lower or upper age correction was closer. Let $w$ be the fraction of eligible windows in the upper group. Then

$$
D_{\rm pooled}=\underbrace{(D_L+D_U)/2}_{\text{equal group weights}}+
\underbrace{(w-1/2)(D_U-D_L)}_{\text{change due to observed weights}}.
$$

| Outcome | Lower closer, net / eligible | Upper closer, net / eligible | Observed (pp) | Equal (pp) | Observed minus equal (pp) |
|---|---:|---:|---:|---:|---:|
| Unshifted | −9 / 2,975 | −12 / 4,622 | −0.276 | −0.281 | +0.005 |
| 25 m forward | −89 / 2,761 | +126 / 4,328 | +0.522 | −0.156 | +0.678 |
| 25 m rearward | +46 / 2,761 | −98 / 4,328 | −0.734 | −0.299 | −0.434 |

Rates are differences in percentage points (pp), rounded independently. The unshifted row includes control warnings. The two displacement rows require all three controls to be quiet. The comparison omits identical corrections and ties in mean absolute exposure error.

The forward contrast changes sign when the groups receive equal weight. The rearward contrast remains negative. This sensitivity calculation holds the rates within each group fixed and asks what their average would be under a different mixture. The two groups may differ in geometry, image quality and history. Equal weighting neither removes these differences nor identifies a causal effect. No camera or report history was altered. Knowing which correction was closer required the simulated position times after scoring.

The [calculation](../airwatch/projection_omit_mix.py) reads the [joint timing categories](metrics/projection_omit_nearest.csv) and uses exact fractions. The [checks](../airwatch/test_projection_omit_mix.py) independently verify the pooled differences against the [passage counts](metrics/projection_omit_mix.csv) and the equal mixture by cross multiplication. Both are included in the commands above.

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
