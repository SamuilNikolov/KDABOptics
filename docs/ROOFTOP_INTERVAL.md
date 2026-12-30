# Common timing uncertainty with irregular exposures

The [simulation](PROJECTION_INTERVAL.md) used 30 Hz images. A field recording can have nonuniform times and gaps in the selected optical track. The [timestamp solver](../airwatch/rooftop_interval.py) finds all distinct choices of exposures as a single offset moves the requested times together. It uses no positions, classifications or residuals.

[Plan](ROOFTOP_INTERVAL_PLAN.md) · [Tests](../airwatch/test_rooftop_interval.py) · [Archive comparison](../airwatch/rooftop_interval_study.py) · [Counts](metrics/rooftop_interval.csv)

## An example where three samples miss a gap

Consider a request at 500 ms with detections at 375, 500 and 532 ms. The track is fixed at 300 ms and receipt is at 540 ms. At query offsets of −125, 0 and +25 ms, every test finds a detection within 50 ms. For **every offset strictly between −75 and −50 ms**, none qualifies. At the two boundaries themselves, the earlier and later detections, respectively, qualify. At +16 ms the two nearest detections are equally distant and the earlier one wins.

```python
from airwatch.rooftop_interval import partition

parts = partition([375, 500, 532], [500], [540], lock=300,
                  tolerance=50, start=-125, end=25)
print(next(r.slots for r in parts if r.contains(-60 * 4)))  # (-1,)
```

All inputs use one integer unit, milliseconds in this example. For a field recording use the calibrated exposure times of the already selected track. Supply an ordered list of request times with `None` for absent updates, together with the corresponding ordered receipt or decision times. Keep missing or unknown states documented upstream. A returned slot is an index into the supplied detections, −1 for an unsupported request, or `None` for an absent request.

## Exact boundaries

For each retained update, discard exposures outside the lock-to-receipt interval and any that cannot meet tolerance for any offset. A decision can change when a request crosses the lock, the receipt, the tolerance limit around an exposure or a midpoint between consecutive candidate exposures. Between these boundaries every choice is constant. Evaluate each boundary separately and one interior point per open interval. Adjacent intervals can give the same answer.

With integer inputs the boundary times are integer or half-integer. The interior representatives therefore require at most quarter units. The returned `left4` and `right4` are offsets multiplied by four. Equal endpoints denote a point, unequal endpoints an open interval. Use all reports at the same offset before computing a warning. Regions are neither equally likely outcomes nor independent observations.

This calculation varies only the query time. It does not change exposure times, reselect the track, move the receipt bins or estimate clock drift. The [manifest check](ROOFTOP_MANIFEST.md) separately tests whether a chosen pair remains eligible under declared uncertainties. Even a pair within tolerance can cease to be nearest. Unknown timing bounds preclude a timing guarantee.

## Verification

The unit tests checked 1,728 small schedules at 17 quarter-unit times each against a direct scan of all exposures. They also cover missing reports, a tie at a half unit, isolated exact matches, invalid timelines, the example above and large changes of time origin.

The [archived comparison](PROJECTION_ONSET_INTERVAL.md) uses a common offset from −125 to +25 ms. We replayed the underlying time assignments on the original 240 tick/s scale. Every point and open region from the general solver contained at least one of the original 37 samples. Each row covers 5,280 histories, 12 scheduled receipts and 37 offsets, for 2,344,320 assignments.

| Optical profile | Stream | Points and intervals | Dropped | Unmatched | Matched | Differences |
|---|---|---:|---:|---:|---:|---:|
| Guarded | Original | 50,644 | 370,925 | 572,022 | 1,401,373 | 0 |
| Guarded | Older | 50,644 | 370,925 | 572,022 | 1,401,373 | 0 |
| Silhouette | Original | 51,276 | 370,925 | 563,014 | 1,410,381 | 0 |
| Silhouette | Older | 51,276 | 370,925 | 563,014 | 1,410,381 | 0 |

An independent reconstruction checked the 203,840 regions and all 9,377,280 assignments including missing outcomes. The streams share the queries, losses and images by design. Unmatched counts include unavailable tracks. Assignment agreement verifies the timing arithmetic for the existing simulated recordings. It gives no estimate of timing accuracy or optical coverage on the roof.

```powershell
python -B -S -m unittest airwatch.test_rooftop_interval
python -B -m airwatch.rooftop_interval_study Results/projection-interval.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/rooftop-interval.sqlite Results/rooftop_interval.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The solver and synthetic tests use the Python standard library. The second command needs the private archives, compatible software, unused outputs and a future UTC cutoff. It retains the boundaries and the value of a representative archived offset for each point and interval. The command stops on any disagreement.
