# Sensitivity to the starting alignment of the simulated clocks

A common ±1 ms change in the requested exposure times removed **36 of 920 new forward warnings** at the original alignment. Moving the starting alignment across one frame period gave a mean of **3.54 losses from 909 initial warnings**. The first count applies at an exact boundary of the simulated clocks. The second weights each starting interval by its length. Neither estimates the frequency of timing errors at the airport.

[Plan](PROJECTION_FRAME_PHASE_PLAN.md) · [Phase counts](metrics/projection_frame_phase.csv) · [Grouped loss integrals](metrics/projection_frame_phase_groups.csv) · [Calculation](../airwatch/projection_frame_phase.py) · [Replay](../airwatch/projection_frame_phase_study.py) · [Tests](../airwatch/test_projection_frame_phase.py)

## What changes with the starting offset?

We shifted all image requests by a common starting offset from −1/60 s to +1/60 s. At each starting offset we first counted the warnings at that alignment. We then counted how many of those same warnings persisted for every further change of up to 1 ms in either direction. A loss means the event was absent somewhere in that neighborhood. A warning gained elsewhere cannot compensate for a loss. The baseline population can differ between starting offsets.

Each comparison retains the same 15,840 scheduled windows on nine simulated development passages. A displaced event requires a new warning relative to a quiet control, with identical report membership in both streams at the offset being evaluated. The unshifted event is a warning in the control itself. The recorded frames, selected tracks and received reports are fixed. The calculation changes which exposure is selected after acquisition.

| Report displacement | Original initial | Original lost | Mean initial | Mean persistent | Mean lost | Loss range including endpoints |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged | 756 | 10 | 753.50 | 752.66 | 0.84 | 0–10 |
| 25 m forward | 920 | 36 | 909.00 | 905.46 | 3.54 | 0–44 |
| 25 m rearward | 809 | 5 | 816.00 | 813.21 | 2.79 | 0–36 |
| 25 m right | 10,346 | 8 | 10,345.25 | 10,344.14 | 1.11 | 0–15 |
| 25 m left | 10,346 | 8 | 10,345.25 | 10,344.14 | 1.11 | 0–15 |

The 3.54 forward losses comprise 0.60 windows with a control warning and 2.94 in which the displaced score fell below five with a quiet control. The mean support loss was zero. One forward window lost support at the negative endpoint, which has zero length. At that endpoint 44 initial events failed to persist. For each lateral direction, support loss accounted for 0.24 and a control warning for the remaining 0.87.

## Exact integration

The 30 Hz exposure times and 25 ms age increments place all possible changes on a 1/120 s grid. Over a frame period the starting offset crosses three internal boundaries and touches two endpoints. Only the 1 ms intervals adjoining those boundaries can contribute to the mean loss. They occupy 8 ms of a 33⅓ ms period, or 24%. A boundary need not change the decision. For the forward displacement, six of the eight adjoining intervals had losses.

Between successive boundaries, each of the four open intervals has length 1/120 s. Each has a constant baseline count. The first and last 1 ms determine its contribution to the integrated loss count.

| Starting offset in units of 1/120 s, endpoints excluded | Initial new forward warnings | Lost in first 1 ms | Lost in last 1 ms |
|---|---:|---:|---:|
| (−2, −1) | 939 | 2 | 19 |
| (−1, 0) | 920 | 0 | 36 |
| (0, 1) | 893 | 9 | 9 |
| (1, 2) | 884 | 0 | 43 |

The four baseline counts average to 909. The eight loss counts sum to 118. Each receives weight 1 ms divided by 33⅓ ms, giving 3.54. The 13 isolated cuts contribute only to the extrema and point results. The 36 losses at zero agree with the [fixed-frame comparison](PROJECTION_FRAME_SUPPORT.md). In particular, the value at zero is also attained just to its left. Averaging the 25 rows equally would put excessive weight on exact ties.

## Repeated observations

| Report displacement | Mean lost per scheduled window (%) | Equal passage weights (%) | Equal weights with one passage omitted (%) |
|---|---:|---:|---:|
| Unchanged | 0.00530 | 0.00625 | 0.00469–0.00703 |
| 25 m forward | 0.02235 | 0.02546 | 0.02057–0.02865 |
| 25 m rearward | 0.01761 | 0.02014 | 0.01667–0.02266 |
| 25 m right or left | 0.00701 | 0.00775 | 0.00612–0.00872 |

The denominator includes abstentions. The omission ranges describe sensitivity to the nine passages. The same recordings contribute throughout. Changing the starting offset neither acquires a new image nor reproduces changes in tracking that a different shutter phase might cause. The assumed interval is a design choice. Real exposure times, report cadence and age estimates need separate measurements.

## Reproduction

Run `python -B -S -m airwatch.projection_frame_phase` for the public calculation and `python -B -S -m unittest airwatch.test_projection_frame_phase` for the tests. The phase CSV uses 60,000 time units per second in the start and end columns. Equal endpoints denote a single point. Otherwise the interval is open. The tick columns refer to the [240 Hz time grid](PROJECTION_RETIMING.md) and include interior representatives. The loss integral sums the count lost times the interval width in the 60,000-unit system. Divide by 2,000 for the mean count. The grouped file combines passages with identical denominators and integrals. Multiplicity counts these passages.

With the original private replay archive and NumPy, run `python -B -m airwatch.projection_frame_phase_study Results/retiming.sqlite Results/phase-check` with a fresh output directory. The calculation checks all 13 archived event counts in each comparison and the loss partition at zero. A second calculation using squared norms and a priority code checked every phase count separately for each recording. Repeating the replay gave identical aggregate files.
