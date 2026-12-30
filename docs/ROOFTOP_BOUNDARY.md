# A valid exposure can accompany a report from before track lock

The [timing inventory](ROOFTOP_COVERAGE.md) formerly checked the exposure time against the end of track selection but could accept a slightly earlier report epoch. The [fixed-track replay](ROOFTOP_INTERVAL.md) required both times to qualify. The inventory now applies the same boundaries to the nominal request and checks the full state interval for bounded timing.

[Plan](ROOFTOP_BOUNDARY_PLAN.md) · [Pair selection](../airwatch/rooftop_schedule.py) · [Boundary tests](../airwatch/test_rooftop_boundary.py)

## A window with two reports

Consider a generated encounter with track selection ending at 2 s. The first update arrives at 2.8 s, with an exposure exactly at lock. The second arrives at 3.8 s and matches an exposure at its state time of 3.5 s. The receipt allowance is 2 ms and the exposure allowance is zero. No other updates arrive. The first window needs both pairs.

| First state interval, microseconds from entry | Nominal window | Bounded window |
|---|---|---|
| 1,999,999 to 1,999,999 | No | No |
| 1,999,999 to 2,000,000 | No | No |
| 1,999,999 to 2,000,001 | Yes | No |
| 2,000,000 to 2,000,000 | Yes | Yes |

Previously the first and third rows both counted as bounded. The second midpoint precedes lock by half a microsecond. Rounding it to a whole microsecond could move it across the boundary. All four cases retain three scheduled windows.

The nominal state midpoint and the chosen exposure must both lie between lock and receipt, inclusive. The existing rejection of a state upper endpoint later than the latest possible receipt still applies. At bounded timing, both full intervals must lie between lock and the earliest possible receipt. The sensor and state intervals must satisfy the 50 ms tolerance at every combination of endpoints. Packet selection is checked separately. Neither interval test establishes a correct optical association.

## Verification

We tested all 128 subsets of seven exposure times at nine exact epochs. Before correction, 160 of the 1,152 eligibility checks differed from the fixed-track solver, all at epochs before lock. Afterwards none differed. Another 8,640 generated cases matched a direct search of eligible exposures and a check of every corner of the time intervals. The two-report examples also retained their results after shifting the origin by plus or minus 10¹⁸ microseconds. The unusually high frequency of boundary cases is deliberate.

~~~powershell
python -B -S -m unittest airwatch.test_rooftop_boundary airwatch.test_rooftop_manifest airwatch.test_rooftop_coverage airwatch.test_rooftop_interval
~~~

This correction affects the proposed field inventory only. The [original image comparison](REPORT_PROJECTION.md) and [interval analysis](PROJECTION_INTERVAL.md) use separate timing routines that already exclude queries before lock. No rooftop measurements or published simulation counts have changed.
