# How much does one common clock narrow the warning bounds?

**A single timing offset shared across all recordings gave 170 to 174 warnings among 3,427 complete controls. The 5% criterion permits 171.** The rate at zero offset was 4.96%. Allowing a different offset for each encounter widened the limits to 160 and 186. Thus even a shared error can change whether this exploratory criterion is met.

[Plan](PROJECTION_PEAK_CLOCK_PLAN.md) · [320 aggregate rows](metrics/projection_peak_clock.csv) · [Grouped counts](../airwatch/projection_peak_clock.py) · [Archive replay](../airwatch/projection_peak_clock_study.py) · [Tests](../airwatch/test_projection_peak_clock.py)

## What changes when the clock is shared?

We held the [encounter thresholds](PROJECTION_PEAK.md) fixed. We applied a common offset to all twelve image requests in each replay and required [complete support throughout the interval](PROJECTION_PEAK_INTERVAL.md). For each offset, we counted encounters with a warning in any of their three windows. With one offset for the panel, the lowest and highest totals are attainable directly. With one offset per group, we summed the minimum counts for each group and then the maximum counts. The same offset must apply to every member of a group. Different groups can attain their extrema separately.

For example, consider two encounters at two offsets. One warns only at the first offset and the other only at the second. Exactly one encounter warns for either shared assignment. Assigning offsets separately allows zero or two warnings.

## Unshifted reports

The table uses the complete-encounter threshold, fitted on nominal unshifted controls. The original reports and age corrections are unchanged. Only the image requests move, from 125 ms earlier to 25 ms later. Of 5,280 encounter replays, 3,427 were complete throughout. Counts of contributing groups exclude those with no eligible observations.

| One offset per | Contributing groups | Groups with a changing count | Minimum | Maximum | Rate range |
|---|---:|---:|---:|---:|---:|
| Entire panel | 1 | 1 | 170 | 174 | 4.96–5.08% |
| Passage | 9 | 5 | 163 | 178 | 4.76–5.19% |
| Recording | 38 | 12 | 161 | 180 | 4.70–5.25% |
| Encounter replay | 3,427 | 26 | 160 | 186 | 4.67–5.43% |

Using the thresholds fitted on the other eight passages gave 188–196 control warnings for a single shared offset. Even the minimum exceeded 171. The held passage was excluded from threshold fitting only. The detector used all nine passages in development.

Over the narrower ±25 ms interval the complete-encounter threshold gave 171–175 warnings under a single offset. The denominator was 3,439 because 12 additional controls were complete throughout that shorter interval. Under the separate simulation with 100 ms of added report age, a single offset over ±25 ms gave 175–179 warnings. Independent offsets per encounter permitted 171–183. A favorable assignment for each replay can therefore suggest that the criterion is attainable even when every shared assignment fails.

## Displaced reports

A comparison required identical contributing reports between the unchanged and displaced streams at every alignment, with the control quiet throughout. For the original reports and complete-encounter threshold, 3,241 encounters met those conditions over −125 to +25 ms for each of the four shifts. A single shared offset gave the following extrema.

| Change in reported position | Minimum warnings | Maximum warnings |
|---|---:|---:|
| 25 m forward | 296 | 440 |
| 25 m behind | 159 | 280 |
| 25 m right | 3,241 | 3,241 |
| 25 m left | 3,241 | 3,241 |

Here, the same extrema were possible with separate offsets per replay. Agreement between the two calculations is specific to these data. At the original threshold of five, 2,899 encounters qualified. The forward count ranged from 410 to 623 with a shared offset and from 408 to 624 with separate offsets.

The extrema in different rows can occur at different times. Subtracting them does not give a paired change at one common offset. Neither the distribution of clock errors on the roof nor an offset selected from the observed agreement is assumed.

## Reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_peak_clock
python -B -m airwatch.projection_peak_clock_study Results/projection-peak-interval.sqlite Results/projection-peak-clock.sqlite Results/projection_peak_clock.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires the matching private interval archive, fresh output paths and a future UTC cutoff. The private file retains eligible totals and warning counts by group at every offset. The aggregate table reports all scheduled groups, the number contributing eligible comparisons and the number whose warning count varied. The control criterion column distinguishes all, some and no assignments meeting 5%. Displacement rows leave it empty.

The 37 samples of the wider interval and 13 of the narrower one cover every possible exposure assignment on the [simulated timing grid](PROJECTION_INTERVAL.md). The tests enumerate every assignment in small examples. Independent counts reconstructed all 320 rows and verified 11,117,600 stored values against the archived warning decisions. These sensitivity bounds do not establish clock performance on a new flight.
