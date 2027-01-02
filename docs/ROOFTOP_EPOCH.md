# Checking the time represented by a position

The [rooftop pilot](ROOFTOP_VALIDATION.md) needs a bound on the time the reported coordinates represent. The receiver can have an accurate clock while the age of the position remains unknown. Version 2 of the [private manifest](ROOFTOP_MANIFEST.md) derives an interval for each new position from its own evidence. The 500 ms delay used in the simulation supplies no field evidence.

[Plan](ROOFTOP_EPOCH_PLAN.md) · [Synthetic recording log](examples/synthetic_rooftop_v2.json) · [Validator](../airwatch/rooftop_manifest.py) · [Tests](../airwatch/test_rooftop_epoch.py)

## What to retain privately

Preserve unmodified camera exposures, independent clock marks, receiver logs, source documentation, clock conversion records and the basis of every uncertainty bound. Use short private references in the `record` fields to locate the supporting material. Review the dependence of the clocks, their drift and the meaning of each source timestamp independently of the aircraft track. A reference can cover a segment if the same evidence applies throughout. Split at a change of source or clock calibration.

The software checks the supplied arithmetic and event order. It cannot verify the private records themselves, detect an undocumented delay, or certify clock independence. Unchecked timestamps stay unknown. Keep measurements of camera delivery and processing delay separate from exposure times.

The [timing source register](ROOFTOP_SOURCES.md) checks these references against a separate description of the events and clock dependencies. The basic manifest check accepts the declared roles. Use the register to identify inconsistent declarations before comparing positions.

## Version 2 fields

Use one manifest for every split. Start from the synthetic example. Retain the [version 1](ROOFTOP_MANIFEST.md#manifest-version-1) geometry, grouping, link, coverage and clock fields with the changes below. Use integer microseconds on the same local reference time axis, except for raw camera readings. All bounds are inclusive. Use worst-case allowances, rounded outward. A standard deviation by itself cannot establish such a bound.

* Set `version` to 2. Add `clock.record` for the camera calibration evidence. Supply at least two check transitions strictly inside the frame interval, distinct from the bracketing fit marks. Retain the existing absolute and relative 25 ms checks, including residual row variation. A failed clock check withholds all timing pairs in this version. All scheduled windows remain in the denominator.
* In `radio`, retain `source`, `height` and `coverage_us`. Replace the segment-wide epoch declaration and receipt allowance with `receipt`, containing `record`, `clock_error_us` and `stamp_error_us`. Include source and receipt documentation in the record. The clock allowance covers reference conversion. The stamp allowance includes digitization and uncertainty in which event the timestamp represents. Add the two allowances. A missing record or allowance gives no receipt bound. Unverified sources cannot supply a qualified comparison.
* Replace each update's `state_us` with `timing`. Keep the first receipt and the same position key on every copy. Put evidence only on the first receipt. Set `timing` to null on every duplicate. The program rejects a second declaration even if it would make the comparison feasible.

### Two sources of an epoch interval

1. **Independent position epoch.** Use `basis` equal to `independent_epoch` with `epoch_us`, `record`, `clock_error_us` and `stamp_error_us`. The time must apply to the position itself. Expand it by the sum of its two allowances on both sides. A timestamp for a measurement earlier than the state to which a position was propagated needs a separate documented conversion.
2. **Independently bounded age at first receipt.** Use `basis` equal to `independent_age`, a `record` and `age_us` containing the lower and upper nonnegative age bounds. Include the whole interval from represented position to first receipt. For receipt time R with uncertainty E and age in [A, B], the outer epoch interval is [R − E − B, R + E − A]. The comparison checks the full interval even if receipt time and epoch errors are correlated. This conservative rule can reject pairs that would pass under a narrower joint model.

For example, a receipt at 3.800 s with a 2 ms allowance and age between 292 and 308 ms gives an epoch between 3.490 and 3.510 s. A duplicate 100 ms later retains that interval. The fixed pair must meet the [50 ms criterion](ROOFTOP_BOUNDARY.md) throughout both the exposure and state intervals. An exact tie goes to the earlier frame. Passing this check does not imply the nearest frame remains the same throughout.

If evidence is absent, use null. To record the reason, supply just a `basis` of `receipt_only`, `last_contact`, `source_update`, `assumed_age` or `target_fit`. None dates a position independently. An undated update can still be the last new update in its receipt bin. The program leaves that slot unresolved instead of reverting to an older report. Keep these records for an explicitly conditional [timing sensitivity analysis](ROOFTOP_INTERVAL.md).

The [worked example in Section VI-D](../paper/sections/discussion.tex) uses that 3.490–3.510 s interval. A nominal exposure midpoint of 3.515 s with an allowance of ±25 ms gives a possible interval from 3.490 to 3.540 s. The largest separation is 50 ms, so the pair meets the inclusive limit. Moving the midpoint 1 ms later makes the separation 51 ms. The [test](../airwatch/test_rooftop_nearest.py) checks the endpoints against the timing inventory and also exercises the first microsecond beyond the limit. The calculation uses hypothetical times.

## Does the nearest exposure stay the same?

The [timing inventory](../airwatch/rooftop_schedule.py) now counts two subsets without changing any decision or denominator. `stable_nearest_pairs` counts bounded pairs for which the same exposure wins throughout the timing intervals. `two_stable_windows` requires at least two such pairs in a scheduled window. This does not fix the remaining reports, the selected optical track or the warning. Neither count affects readiness for review.

Consider a generated example with exposures at 2,483,333 and 2,516,667 microseconds. The earlier frame wins an exact tie at 2,500,000. Expanding the position interval by one microsecond on either side preserves the 50 ms tolerance for that frame, but the later frame wins at the upper endpoint. With one further exact pair and no other reports, the encounter still contributes three scheduled windows and one bounded window. The count with at least two stable pairs falls from one to zero.

### Two stable pairs can accompany a change in the warning

The [decision example](../airwatch/test_rooftop_nearest.py) uses a common shift of the requested times between −1 and +1 microsecond. Two reports at 2.5 and 3.5 s retain their respective exposures and horizontal residuals of four scaled units each. A third at 4.5 s lies exactly between frames at 4,483,333 and 4,516,667 microseconds. The fourth report is missing. All vertical residuals are zero.

At zero or a negative offset, the earlier third frame contributes six units. The score is 14/3, below five. A positive offset selects the later frame with eight units. The score is then 16/3, above five. All three reports remain paired throughout. This constructed example establishes why the pilot must replay the decision itself. It gives no frequency for such changes.

### Conservative test

First require the fixed pair to pass the existing bounds, including stability of the radio update. Write the position interval as [a, b], the nominal time of the winning frame as t and the common absolute frame allowance as f. Allow each frame to move independently within its interval. From the strictly ordered list of nominal times, consider the immediate predecessor p and successor s, including frames outside the nominal search interval.

* If p + f reaches the end of track selection, require t − p > 2f and 2a > p + t + 2f.
* If s − f is no later than the latest possible receipt, require s − t > 2f and 2b ≤ t + s − 2f.

Skip an absent neighbor. The separation conditions exclude touching or overlapping time intervals around the selected frame. Every earlier frame is then bounded above by p + f and every later frame below by s − f. The two midpoint inequalities use the latest possible left boundary and earliest possible right boundary. Equality on the left favors the predecessor. Equality on the right favors the selected frame. The bounds suffice even when the clock errors are dependent. Failure leaves stability unresolved, since physical clock constraints may rule out some combinations.

The [direct enumeration](../airwatch/test_rooftop_nearest.py) checks every nonempty subset of four synthetic frame times, all integer position intervals between 0 and 8 microseconds and frame and receipt allowances of 0 or 1 microsecond. Of 1,944 bounded cases, 1,222 retained the same nearest frame. The inequalities agreed with an independent search over every allowed integer timestamp in all 1,944 cases. Separate tests cover overlapping intervals and large changes of time origin. These are checks on constructed cases, with no estimate of the prevalence of unstable pairs in the field.

## Checks on generated records

~~~powershell
python -B -S -m airwatch.rooftop_manifest docs/examples/synthetic_rooftop_v2.json
python -B -S -m airwatch.rooftop_coverage docs/examples/synthetic_rooftop_v2.json
python -B -S -m unittest airwatch.test_rooftop_nearest
python -B -S -m unittest airwatch.test_rooftop_epoch airwatch.test_rooftop_manifest airwatch.test_rooftop_coverage airwatch.test_rooftop_boundary airwatch.test_rooftop_interval
~~~

The generated recording has six direct epoch intervals and six intervals derived from age. They reproduce the twelve declared intervals in version 1. Each row below changes only the stated evidence. Nominal and bounded columns count windows with two or more qualifying pairs.

| Synthetic input | Scheduled windows | Nominal | Bounded |
|---|---:|---:|---:|
| Original evidence | 3 | 3 | 3 |
| Age range 240–360 ms on the first three updates | 3 | 3 | 2 |
| No timing evidence for the first three updates | 3 | 2 | 2 |
| Camera check outside its reference interval | 3 | 0 | 0 |

The `first_update_evidence` counts describe the submitted evidence for distinct position keys within each recorded encounter, including radio-only records and positions outside the replay bins. They precede segment qualification. The same flight recorded twice can contribute twice. The timing counts are independent of geometry, track selection and linkage. A complete audit requires all checks, including manual review of the evidence before analysis. These examples test record handling only. No field comparison has qualified.
