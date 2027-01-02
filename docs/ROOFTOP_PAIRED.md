# Counting paired outcomes for the proposed rooftop pilot

**Rehearsal only.** The example uses constructed scores. No footage or observed aircraft position enters this calculation. The purpose is to keep every optical entry in the denominator when an offline comparison fails, and to separate a change in report membership from a change in the decision on the same reports.

[Trial protocol](ROOFTOP_VALIDATION.md) · [Manifest](ROOFTOP_MANIFEST.md) · [Timestamp screening](ROOFTOP_SOURCES.md) · [Comparison](../airwatch/rooftop_paired.py) · [Checks](../airwatch/test_rooftop_paired.py)

~~~text
python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_paired.json
python -B -S -m unittest airwatch.test_rooftop_paired
~~~

Use the [indexed outcomes](ROOFTOP_TRACK.md) for the pilot. The version 1 example below checks counts and masks only. Version 2 verifies the contributing exposure on the selected track as well.

Use the [version 3 check](ROOFTOP_SCORE.md) when rectified anchors and projected positions are available. It verifies report keys and scores in addition to the exposure indices. All three examples are constructed.

## Inputs and ordering

Use the version 2 manifest and timing source register for all splits, plus one private outcomes file in the form of the [constructed example](examples/synthetic_rooftop_paired.json). Keep field files under the ignored Results directory. The command reads the three files locally and prints only counts, rates and fixed categories. Do not publish small field groups without a separate disclosure review.

1. Mark each entry from video independently of the reports. Freeze the optical track and exposure choice before comparing positions. An independent association is required. Retain the original updates. For the second condition, shift a copy 25 m along the recorded horizontal track at each update. This direction may differ from the actual course. The check expects the declared condition `forward_25m` and `fixed_track_and_exposures` set to true.
2. Use exactly one entry per recording and flight pair in the manifest, excluding radio-only encounters. The entry contains three windows in order, even for an ambiguous association, an incomplete video or an unusable track. Each window has a control and a forward result.
3. In each result, `mask` is the sum of 1, 2, 4 and 8 for included reports in chronological order within that four-slot window. For example, 5 retains the first and third slots. A missing comparison may use zero. Fewer than two reports requires a null score. Otherwise give a finite nonnegative score from Eq. (4) of the [paper](../paper/manuscript.pdf). The warning threshold includes five.
4. The check reconstructs the bounded slots after timestamp screening. Only a subset of those slots may be scored. A failed geometry or clock check, missing timing provenance for the camera or receiver, an unresolved link, an unfrozen recording or a short optical selection prefix requires empty masks. An unsupported position epoch withholds that slot. The original timing inventory remains available separately.

The version 1 comparison accepts the declared exposures and scores. The [indexed version](ROOFTOP_TRACK.md) checks the selected frames. Both require separate checks of track identity, the scores and [warning stability](ROOFTOP_INTERVAL.md).

## Interpreting the constructed example

| Window | Control mask | Forward mask | Control score | Forward score | Outcome |
|---|---:|---:|---:|---:|---|
| 1 | 15 | 15 | 4 | 5 | Gain |
| 2 | 3 | 3 | 5 | 4 | Loss |
| 3 | 7 | 11 | 4 | 6 | Different reports |

Both conditions have three usable windows. The raw warning counts are one and two. The matched comparison has one gain and one loss, hence zero net change. The remaining window contributes to the raw counts only. Gains are one of three scheduled windows and one of one matched quiet controls. The latter percentage is undefined when there is no matched quiet control.

The `warning_balance` output gives the [raw change, matched change and remainder](PROJECTION_BALANCE.md). Unmatched warnings include both one-sided availability and decisions on different reports. The `changed_original` and `changed_displaced` fields count warnings specifically in the latter group. In the example the raw increase of one comes entirely from changed reports.

The eight mutually exclusive outcomes are neither usable, control only, forward only, different reports, both quiet, gain, loss and both warned. Only the last four have identical membership and at least two reports. The histogram `by_matched_windows` counts optical entries with zero through three matched windows in order. All optical entries schedule three windows. Radio-only observations are counted separately.

For matched coverage, gains and losses, the pooled rate divides the count by all scheduled windows. Equal flight weighting first calculates this fraction within each flight across its recorded views and then takes the mean over flights. Equal session weighting does the same by acquisition session. The pairing summary counts flights and sessions with optical entries. The timestamp inventory also includes radio-only records. These descriptive comparisons supply no confidence interval for independent flights.

In a second constructed test, the same flight has three recorded views, each with a gain. One unlinked entry shares their session. A second session contains one more flight without usable reports. The pooled rate is 3/15 or 20%, the equal flight rate is 11.11%, and the equal session rate is 12.5%. The two unavailable entries remain in all three calculations.

## Exit status

Zero means the input passed the structural and manifest checks. It does not imply any matched comparisons. Status 2 means the timing or recording record needs review. All split summaries are withheld if an acquisition session, flight or known aircraft crosses splits. Status 1 indicates an unreadable or inconsistent input, including a score on a withheld slot. A warning on an original report remains a discrepancy unless a separate reference establishes a false alarm.
