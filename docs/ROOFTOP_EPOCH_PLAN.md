# Can the represented position time be checked without assuming a common delay?

**KD-635.** In the [simulation](PROJECTION_CLOCK_AUDIT.md), 37,630 of 37,823 selected exposures were within 25 ms of the request. Only 10,100 were within 25 ms of the represented epoch. These results motivated a stricter record of timing evidence for the proposed [field pilot](ROOFTOP_VALIDATION.md). They do not establish an allowance for field report age.

## What should the record establish?

The [first manifest](ROOFTOP_MANIFEST.md) accepts a declared state interval on each update. Preserve it for reproducibility. Add a second version that derives the interval from independent timing evidence and records where a reviewer can check that evidence. Use the existing clock fit, schedule, association rules, three windows per optical entry and separate coverage totals for each split. The check must work without positions, images, network access or a common delay estimate.

* Require separate receipt clock and timestamp allowances. For a represented epoch with an independent timestamp, apply its own clock and timestamp allowances. For an independently bounded age at first receipt, subtract both age endpoints from the full receipt interval in reverse order.
* Keep unknown epochs unknown. Neither the last contact nor a source update, arrival time, age assumed from simulation or delay fitted to the target track supplies independent evidence. A subsequent copy cannot refresh an update or supply retrospective evidence for its first receipt.
* Preserve a failed calibration, unverified source, missing evidence, missing update and uncertain timing in the ledger. Do not silently substitute an earlier timed packet for an undated winner. Prevent a failed camera check from contributing bounded comparisons in the new version. Keep timing eligibility separate from geometry, linkage and warning outcomes.

## Acceptance

Test direct timestamps and age ranges against independent enumeration of endpoint errors. Cover a receipt near a bin edge, a half-unit midpoint, exact 50 ms tolerance, a failure by one microsecond, timestamp duplication, deficient camera checks, whole-session split conflicts and changes of time origin. Verify that the output contains only counts and fixed labels. Demonstrate the change in usable timing windows on synthetic inputs. Avoid releasing any field data. A successful software check cannot establish the independence of clocks or the accuracy of the supporting records.
