# A nominal encounter limit can depend on report time

**The encounter threshold gave 170 unshifted warnings among 3,427 complete histories at the nominal alignment. The number consistent with the timing interval ranged from 160 to 186.** The 5% criterion permits 171. At the threshold fitted on the other eight passages, even the lower count was 179.

[Plan](PROJECTION_PEAK_INTERVAL_PLAN.md) · [80 aggregate rows](metrics/projection_peak_interval.csv) · [Calculation](../airwatch/projection_peak_interval.py) · [Replay](../airwatch/projection_peak_interval_study.py) · [Tests](../airwatch/test_projection_peak_interval.py)

## Same denominator throughout the interval

We used the original Guarded recordings and report histories. A common offset moved the requested image times for all twelve receipts in an encounter. We examined [all distinct exposure assignments](PROJECTION_INTERVAL.md) from −125 to +25 ms. Each of the 5,280 encounters retained three scheduled windows. The following table concerns only the 3,427 complete at every alignment, including zero. Another 18 were complete at zero but lost support at one or more other alignments.

We applied the [frozen cutoffs](PROJECTION_PEAK.md) unchanged. A warning occurred when at least one of the three windows reached five under the fixed rule or exceeded the fitted boundary under a calibrated rule. The warning could move from one window to another.

| Calibration unit | Warned at zero | Always warned | Decision changed | Always quiet | Unshifted warning bounds |
|---|---:|---:|---:|---:|---:|
| Fixed threshold of five | 472 | 436 | 92 | 2,899 | 12.72–15.41% |
| Window | 306 | 282 | 43 | 3,102 | 8.23–9.48% |
| Complete encounter | 170 | 160 | 26 | 3,241 | 4.67–5.43% |
| Complete encounter, other passages | 194 | 179 | 28 | 3,220 | 5.22–6.04% |

The lower count includes only histories that warned throughout. Adding all histories with a changing decision gives the upper count. Each history can take a different alignment. The [shared clock calculation](PROJECTION_PEAK_CLOCK.md) narrows the 160–186 control range to 170–174 under a single common offset. They are sensitivity bounds. No probability distribution was assigned to the offsets.

At the complete-encounter threshold, even the narrower ±25 ms interval gave 168 to 180 warnings among 3,439 controls (4.89–5.23%). The previously reported 172/3,445 used all histories complete at zero, including six outside this narrower comparison. The threshold was fitted on those nominal controls. Excluding a passage from calibration did not exclude it from detector development.

## Cost of lowering the control rate

We displaced copies of the reports and kept the exposure assignment fixed within each paired comparison. Each shift required three complete windows with identical report membership between streams at every alignment and an unshifted history that stayed quiet. The numbers below count warnings present at every alignment, including zero.

| Rule | Eligible controls | 25 m forward | 25 m behind | 25 m right | 25 m left | Forward on common 2,899 |
|---|---:|---:|---:|---:|---:|---:|
| Fixed | 2,899 | 408 | 291 | 2,899 | 2,899 | 408 |
| Window | 3,102 | 397 | 257 | 3,102 | 3,102 | 262 |
| Complete encounter | 3,241 | 296 | 159 | 3,241 | 3,241 | 140 |
| Other passages | 3,220 | 314 | 168 | 3,220 | 3,220 | 161 |

The threshold fitted on complete encounters removed 268 of the 408 persistent forward responses on common controls. It admitted 342 additional quiet controls, of which 156 responded. Thus comparing 296 with 408 alone understates how often the response changed. Both lateral directions retained every response on common controls.

For the same complete-encounter rule, 296/3,241 (9.13%) of eligible controls gave a persistent forward response. Another 144 changed their decision within the interval. Among all 5,280 scheduled encounters, 5.61% gave a persistent response. The equal-passage mean was 6.81% and ranged from 5.31% to 7.66% on omitting each passage in turn. These descriptive comparisons reuse nine simulated passages.

In the separate stream with 100 ms of added report age, 227 of 3,237 eligible controls gave a persistent forward response under the same rule. The underlying reports changed between streams. The two eligible sets can differ, so subtracting those counts would not measure paired losses.

## Reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_peak_interval
python -B -m airwatch.projection_peak_interval_study Results/projection-interval.sqlite Results/projection-peak.sqlite Results/projection-peak-interval.sqlite Results/projection_peak_interval.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires compatible private archives, fresh destinations and a future UTC cutoff. The local archive retains the decisions at all 37 offsets, limits and encounter outcomes for both bands. The parents retain the time assignments, masks, residuals, schedule and simulation conditions.

The table reports `nominal` on all histories eligible at zero and `nominal_on_eligible` only among those eligible throughout. The two percentage bounds use the latter denominator. The 5% checks apply only to controls. The paired columns use the intersection across all four rules. The equal-weight and omission columns use the full schedule.

An independent computation rederived the cutoffs by sorting original controls, reproduced 23,443,200 window decisions including 16 boundary ties and checked 3,801,600 encounter flags and 2,272 numerical summary entries. Tests reconcile the fixed rule with the earlier interval results and nominal decisions with the encounter calibration. Persistence under retiming does not establish a navigation fault.
