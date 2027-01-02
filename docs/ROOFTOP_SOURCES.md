# Which event does each timestamp describe?

The [rooftop timing protocol](ROOFTOP_EPOCH.md) needs the time represented by the coordinates. A camera clock can establish when a row was exposed. A receiver clock can establish when a message arrived. Neither event dates the position inside that message. Even if an arrival and a camera exposure agree to the microsecond, the position could be older.

The [source check](../airwatch/rooftop_sources.py) compares a version 2 manifest with a separate register prepared from device documentation and calibration records. It withholds unsupported time bounds before rerunning the [coverage calculation](ROOFTOP_COVERAGE.md). The check is retrospective and uses no aircraft coordinates or image residuals. The examples below use generated observations only.

## At setup

1. Trace the timestamp from the event that produced it through any conversion to the recording timebase. Preserve the raw value, clock units, rollover convention, processing steps, applicable calibration interval and evidence for the uncertainty allowance. If events change meaning between firmware or log formats, record them separately.
2. Identify the event independently of the aircraft track. The FAA distinguishes measurement at the source, broadcast and the applicability of the transmitted position. For a synchronized system, applicability follows the designated UTC epoch. For an unsynchronized system it follows the start of transmission. [FAA AC 20-165B, Appendix C, Sections C.4.7–8](https://www.faa.gov/documentlibrary/media/advisory_circular/ac_20-165b.pdf#page=97)
3. List the clock dependencies of each event, including common reference clocks. Separate repeatable offsets from message-specific error. Include both in a conservative interval, with rounding directed outwards. A standard deviation describes variability and supplies no finite worst-case bound on its own.
4. Keep these records private. Have a second reviewer trace each event definition and bound before reviewing any aircraft residuals. Retain the original recording and the reasons for any withheld measurements.

## Run the generated example

From the repository root, run

~~~powershell
python -B -S -m airwatch.rooftop_sources docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json
python -B -S -m unittest airwatch.test_rooftop_sources
~~~

For a field visit, replace both paths with private copies in the ignored results directory. The [example register](examples/synthetic_timing_sources.json) uses version 1 of the register format alongside [version 2 of the manifest](examples/synthetic_rooftop_v2.json). The original manifest check remains available without the register. It checks the declared intervals and cannot resolve a disagreement about what a timestamp denotes.

Each register row describes one evidence record. Give different fields in the same log distinct references. A register may describe several segments if the evidence and calibration apply to each.

For example, a documented conversion from transmission time to the applicable epoch needs its own reference, including the operating mode and conversion uncertainty. Keep the underlying transmission record. A ground receiver date or display refresh alone does not establish that conversion. Evidence for the declared applicability of a position also does not establish that its coordinates were accurate at that epoch.

| Field | What to record |
|---|---|
| `record` | Unique local reference matching the evidence in the manifest. Reuse it for multiple observations of the same kind covered by the same evidence. |
| `event` | One of `exposure`, `first_receipt`, `position_epoch` or `age_at_first_receipt`. Other documented events can be recorded as `source_measurement`, `transmission`, `publication`, `processing` or `unknown`. These last five cannot be used directly for any of the four roles. |
| `clock_groups` | List of distinct private labels for shared oscillators, offsets, conversions or time references. Use the same label for the same dependency throughout. Use null if unreviewed. |
| `uncertainty` | Use `outer_bound` only if the manifest allowances cover all relevant errors, including common offsets. Use `standard_deviation` for dispersion alone, or `unknown`. |
| `independent_of_target_fit` | True only if neither the event nor its bound was inferred by fitting the target's observed track or tested coordinates. False or null withholds the evidence. |

The age interval must cover the entire span from represented time to first receipt. If an epoch is obtained by subtracting an age bound from the first receipt, retain both records and check the clock groups of both. Shared dependencies are reported by pairs of source roles for each segment. They leave the full outer bounds intact. Disjoint labels do not establish statistical independence. A clock group may also affect many successive updates within a single role, even if it is absent from every other role.

## Worked audit

In the [example](examples/synthetic_rooftop_v2.json), the second position arrives at 3.800 s with a 2 ms receipt allowance. A separate age record bounds its age between 292 and 308 ms. The position epoch lies in [3.490, 3.510] s. Removing the age record leaves the first receipt and video unchanged. Neither supplies the missing interval.

Each row starts with the same twelve scheduled updates. Six epochs are documented directly and six through age bounds. Three windows remain in the denominator throughout.

| Change to the generated evidence | Bounded pairs | Windows with at least two bounded pairs |
|---|---:|---:|
| All four sources documented | 12 | 3 |
| Remove the age record | 6 | 3 |
| Label the epoch source as first receipt | 6 | 3 |
| Give the first three updates a camera or receipt reference | 9 | 2 |
| Remove both position timing sources | 0 | 0 |
| Describe the camera allowance only as a standard deviation | 0 | 0 |

Errors spread across windows can halve the number of bounded pairs without changing the window count. Retain both counts. If the last new report in a bin lacks timing evidence, the bin stays unresolved. Never substitute an earlier timed position or rebase an age on a duplicate.

## Reading the result

* `checked` counts references by role, including repeated uses. The position roles count only records claiming independent evidence. Missing or unsupported timing declarations remain visible in the screened manifest.
* `withheld` counts rejected references by role and first failing check. The register must contain a matching event, an independent basis, a documented outer bound and clock groups. Withholding never deletes a report or shifts a bin.
* `shared_clock_segments` counts segments with overlapping declared clock groups between qualifying references. It does not estimate a correlation coefficient, certify a clock or reduce uncertainty.
* `original_bounded_windows` is the count before checking the register. Use `screened` for the resulting manifest and split coverage. Do not select the larger count. The check cannot authenticate a record, detect a false declaration or establish aircraft identity.

Exit 0 permits manual review, 2 flags incomplete or conflicting evidence and 1 indicates an unreadable or malformed input. No filenames, record references, observation times or clock names appear in the report.

The [timing calculation in Section V-J](PROJECTION_AGE_DECISION.md) assumes a specific Gaussian error law for an additional age measurement. A register of bounded intervals supplies no such distribution. An independent reference and repeated calibration measurements would be needed before applying those probabilities to a device.
