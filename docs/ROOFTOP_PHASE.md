# How much timing error can a regular camera tolerate?

With the [paper's example](../paper/manuscript.pdf#page=12), the exposure midpoint can differ from the estimated position epoch by **15 ms** in either direction. A complete stream at exactly 30 frames/s admits 90% of initial frame phases. With perfectly periodic 1 Hz epochs, the other 10% miss the timing test for all twelve reports. A complete 60 frames/s stream meets this particular limit at every phase.

These are lengths of phase intervals under idealized schedules. No footage, position reports or measured phone performance enter the calculation.

## Derivation

Let $t_e$ and $t_m$ be the midpoints of the exposure and position time intervals. Write $a$ and $b$ for their respective half widths in milliseconds. The [pairing rule](ROOFTOP_EPOCH.md) requires

$$
\lvert t_e-t_m\rvert+a+b\le 50.
$$

A receipt at $3.800\pm0.002$ s with age between 292 and 308 ms gives a position interval of $[3.490,3.510]$ s. Thus $b=10$ ms already includes receipt uncertainty. With $a=25$ ms, the remaining allowance is $r=50-a-b=15$ ms. These are inclusive worst-case bounds. Neither is a standard deviation.

For a regular frame spacing $T=1000/f$ ms at $f$ frames/s, the nearest nominal exposure is at most $T/2$ away from an interior epoch. With every frame available, every phase meets the separation test if and only if $r\ge T/2$. For the stated camera budget this requires a position half width no greater than $8\frac{1}{3}$ ms at 30 frames/s or $16\frac{2}{3}$ ms at 60 frames/s. An equivalent way to qualify all phases at 30 frames/s with a 10 ms position half width is to reduce the camera budget to $23\frac{1}{3}$ ms or less.

## Why the window count depends on cadence

Assume one new report per second at fixed age, with stable receipt selection, all frames present on the selected track and no exclusions at either end of the allowable time interval. Let $x$ be the exposure phase relative to the first position epoch. The distance from epoch $i$ to its nearest nominal frame is

$$
d_i(x)=\min_{k\in\mathbb Z}|x+kT-1000i|,\qquad i=0,\ldots,11.
$$

We counted $d_i(x)\le r$. Two or more qualifying pairs in a block of four give timing coverage. The set of passing reports can change only at phases $(1000i\pm r)\bmod T$. We integrated the block counts over one period by partitioning at those boundaries. A single exact boundary has zero length. Equality still passes for a specified phase, including when $r=0$.

At any integer rate the phase repeats every second. All twelve reports therefore pass together or fail together. The proportion of phases passing is $p=\max(0,\min(1,2r/T))$. For comparison, if each report had a new independent uniform phase, the fraction for a block would instead be $q=1-(1-p)^4-4p(1-p)^3$. All three blocks would pass with probability $q^3$. At 30 frames/s those assumptions give 99.63% per block instead of 90%.

## Design calculations

The first three time columns are in microseconds. The remaining columns are percentages. Pair and Window average the respective counts over a uniform initial phase. None and All three refer to the number of qualifying windows in a twelve-report encounter. The last two columns assume independent phases as a comparison only.

| fps | Camera (µs) | Epoch (µs) | Margin (µs) | Pair | Window | None | All three | Independent window | Independent all |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 | 25000 | 10000 | 15000 | 72.00 | 72.00 | 28.00 | 72.00 | 93.06 | 80.60 |
| 25 | 25000 | 10000 | 15000 | 75.00 | 75.00 | 25.00 | 75.00 | 94.92 | 85.53 |
| 30000/1001 | 25000 | 10000 | 15000 | 89.91 | 92.91 | 0.00 | 78.72 | 99.62 | 98.86 |
| 30 | 25000 | 10000 | 15000 | 90.00 | 90.00 | 10.00 | 90.00 | 99.63 | 98.89 |
| 60 | 25000 | 10000 | 15000 | 100.00 | 100.00 | 0.00 | 100.00 | 100.00 | 100.00 |
| 30 | 25000 | 5000 | 20000 | 100.00 | 100.00 | 0.00 | 100.00 | 100.00 | 100.00 |
| 30 | 25000 | 15000 | 10000 | 60.00 | 60.00 | 40.00 | 60.00 | 82.08 | 55.30 |
| 60 | 25000 | 20000 | 5000 | 60.00 | 60.00 | 40.00 | 60.00 | 82.08 | 55.30 |

At $30000/1001$ frames/s, 30 frame intervals take 1001 ms. The nearest-frame phase therefore shifts by 1 ms per report. In units of $T/1001$, each report fails on an arc of length 101 and consecutive arcs shift by 30. A window fails if the phase lies in at least three of four arcs. The two consecutive triple intersections each have length 41 and overlap by 11, giving a union of 71. The three window failure sets are disjoint since their starting phases differ by 120 units. The fraction qualifying in all three windows is $1-3(71/1001)=788/1001$, or 78.72%. The same rate gives better average window coverage than exactly 30 frames/s and fewer fully covered encounters.

## Applying this to a rehearsal

1. Preserve nominal exposure times, uncertainty bounds and gaps for the actual lens and recording mode. Include conversion, row timing and residual clock error in the camera allowance. Check the represented position time independently of aircraft images.
2. Run the [recording and track checks](ROOFTOP_TRACK.md) separately, with the earlier frame winning a tie. Confirm that the reported update remains in its receipt slot. Both selected intervals must start at or after track selection and end by the earliest possible receipt. Use only slots accepted on both the recording and the frozen track.
3. Count coverage, stability of frame choice and stability of the warning separately. At 60 frames/s one missed detection exactly at the epoch can leave the nearest tracked exposure 16.67 ms away, beyond the example's 15 ms allowance. Even a complete track that meets the separation criterion need not have a [unique nearest frame throughout the uncertainty interval](ROOFTOP_EPOCH.md#does-the-nearest-exposure-stay-the-same). Check the [decision over admissible times](ROOFTOP_INTERVAL.md).

The recorder's nominal rate does not establish a bound on actual spacing. Variable age, dropped frames, cadence drift, exposure duration, uncertain identity and the time needed to process an image require separate measurements. Do not select a recording mode from this table alone.

## Reproducing the calculation

Run `python -B -S -m airwatch.rooftop_phase` for the table or supply all three inputs, for example `python -B -S -m airwatch.rooftop_phase --fps 30000/1001 --camera-us 25000 --epoch-us 10000`. The [calculation](../airwatch/rooftop_phase.py) uses rational arithmetic before display rounding.

The [tests](../airwatch/test_rooftop_phase.py) compare the masks for all twelve reports with the existing [assignment procedure](../airwatch/rooftop_track.py) on 1,076 constructed schedules. Each row uses a uniform phase grid whose edges include every crossing, evaluated at cell midpoints. The tests round frame times to integer microseconds for the procedure and verify the resulting masks. Additional cases exercise an exact tie, the first microsecond beyond tolerance, missing track observations, missing recorded frames, the selection and receipt boundaries and an unstable update. Run `python -B -S -m unittest airwatch.test_rooftop_phase` for these checks.
