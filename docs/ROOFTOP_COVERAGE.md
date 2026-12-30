# How many encounters survive a timing check?

The [manifest validator](ROOFTOP_MANIFEST.md) counts eligible windows. A visit with three eligible windows could have three partially observed aircraft or one completely observed aircraft. The [coverage inventory](../airwatch/rooftop_coverage.py) retains the distribution over encounters in each split. No rooftop session has yet qualified for analysis.

[Plan](ROOFTOP_COVERAGE_PLAN.md) · [Generated examples and tests](../airwatch/test_rooftop_coverage.py) · [Rooftop protocol](ROOFTOP_VALIDATION.md)

~~~powershell
python -B -S -m airwatch.rooftop_coverage docs/examples/synthetic_rooftop.json
python -B -S -m unittest airwatch.test_rooftop_coverage airwatch.test_rooftop_manifest
~~~

Use Python 3.11 or later. For the pilot, substitute one private manifest covering **all** splits and devices. The command reads no images or position coordinates and writes no files. The output contains aggregate counts, percentages and fixed review codes. Keep small groups private. A missing recording cannot be detected from the manifest alone.

## Reading the result

The original validator and the inventory use the same pass through the clock fit and schedule. The `manifest` section retains every review issue. Exit 0 means complete for manual review, 2 flags incomplete or conflicting evidence, and 1 indicates an input error. A session, flight or known aircraft shared across splits suppresses the entire `by_split` table. Otherwise each represented split has a separate entry, even when it contains only receiver observations.

* Each optical entry in a recording schedules three windows of four slots. Each window needs at least two eligible pairs. Nominal timing uses the selected update and the nearest eligible exposure. Bounded timing checks the fixed pair and update selection under the declared allowances. These counts precede optical tracking, association review, projection and scoring. An unsupported window has no warning outcome.
* In `nominal_to_bounded`, rows give the number of nominal windows and columns give the number with bounded timing. Both run from zero to three. Every encounter enters exactly one cell. The two margins are reported as `by_count`. The two middle bins represent partial histories. The `bounded_by_link` counts retain ambiguous and unlinked entries, including any with three eligible windows.
* The `flights` and `sessions` counts include groups without an optical entry. A radio-only record contributes no optical windows. An optical encounter without a report contributes three scheduled windows and zero eligible windows. Failed geometry, short clips and clock failures remain in the audit.
* `window_pct` is the percentage of scheduled windows meeting the timing criterion. `complete_pct` is the percentage of optical encounters with all three windows eligible. The pooled percentages count each recording of a flight separately. For `equal_flight` and `equal_session`, form each percentage within a group over all its optical entries and average those percentages. A group with no optical entry is outside that denominator. A group with optical entries and no eligible windows contributes zero. The number of contributing groups is explicit, and a rate with an empty denominator is null. A second view adds observations within a flight without increasing the number of flights.

## An example with unequal numbers of views

In the [generated series](../airwatch/test_rooftop_coverage.py), one flight appears on two cameras, a second has no report and a third appears only in a short recording. There is also one radio-only flight. The two visits have different numbers of optical entries.

| Visit | Optical entry | Nominal windows | Bounded windows |
|---|---|---:|---:|
| A | First flight, first camera | 3 | 3 |
| A | First flight, second camera | 3 | 1 |
| A | Unlinked flight | 0 | 0 |
| B | Short recording | 1 | 1 |

The timing allowances remove two windows. The remaining five of twelve give 41.67% pooled coverage. The three flight fractions are 4/6, 0/3 and 1/3, averaging 33.33%. The two visit fractions are 4/9 and 1/3, averaging 38.89%. Only the first recording of the first flight retains all three windows. The tests also exercise every possible transition, a missing clock, an empty roster, a cross-split conflict and malformed inputs.

## Counting check on the simulation archive

We separately checked the grouping arithmetic with the [existing simulated control masks](PROJECTION_ENCOUNTER.md). A four-bit mask records which reports contributed to an **image comparison**. These masks already incorporate track and projection failures. For this check we supplied the same observed count to both margins of the inventory. No field timing bounds or sessions were inferred.

The [check](../airwatch/rooftop_coverage_check.py) compared each mask against its original decision code and reconciled the histograms with the [published counts](metrics/projection_encounter.csv). The eight combinations of detector and timing rule accounted for 126,720 window entries across 42,240 encounter replays. All agreed. An independent tally from the decision codes reproduced the pooled and equal-passage percentages. The same nine simulated passages recur throughout.

| Shared correction, original controls | Zero | One | Two | Three | Pooled complete | Mean complete by passage |
|---|---:|---:|---:|---:|---:|---:|
| Guarded | 1,441 | 21 | 373 | 3,445 | 65.25% | 58.92% |
| Silhouette | 1,440 | 8 | 309 | 3,523 | 66.72% | 64.87% |

For Guarded, 11,102 of 15,840 scheduled windows were usable (70.09%). The mean of the nine passage percentages was 63.91%. The difference arises from unequal numbers of recordings. These are descriptive statistics for a fixed simulation panel. The field visit will need its own counts.

~~~powershell
python -B -S -m airwatch.rooftop_coverage_check Results/projection-encounter.sqlite Results/projection_encounter.local.json
~~~

The last command requires the matching private simulation database and its original provenance file. The reference table is included in the repository.
