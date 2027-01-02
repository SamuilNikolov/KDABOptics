# Can a longer interval help with the same number of observations?

In the [reversal study](PROJECTION_VECTOR_REVERSAL.md) both lateral signs were correct in 1,135 of 3,445 complete encounters by 6 s and 3,105 by 14 s. The second fit used more observations over a longer interval. This exploratory comparison asks how the result changes when the number of observations is fixed. It uses the same nine simulated development passages.

## Sample and measurement

Use the original Guarded track and shared age correction. Keep the 5,280 scheduled replays in the accounting. Require at least two valid pairs in each of the three original four-receipt windows for inclusion here. Check that the unshifted and both displaced copies have identical report masks and that the two 25 m lateral shifts first warned at 6 s. Keep the original warning times. Refit the displacement only. Do not select by residual, quality, shift direction or success.

Let $k$ be the number of valid pairs through 6 s and $n$ their total through 14 s. Then $k$ is 2, 3 or 4 and $k+4\le n\le k+8$. Order valid pairs by receipt and number them from 0 to $n-1$. Each pair uses the exposure originally matched to that report. Compare four selections.

1. **Early.** Take the first $k$ pairs. These reproduce the first fit.
2. **Spread.** Take the pair nearest in rank to $j(n-1)/(k-1)$ for $j=0,\ldots,k-1$, resolving a tie toward the earlier receipt. This includes the first and last pairs. Evenly spaced ranks need not give evenly spaced times.
3. **Late.** Take the last $k$ pairs. This also ends at the last available report, but need not lie entirely in the final window.
4. **All.** Take all $n$ pairs. This uses exactly the endpoints of Spread and reproduces the original final fit.

Use all four selections for the same encounters, including the 474 with at least one unshifted warning. Repeat the main counts on the 2,971 with quiet controls. The 394 partial and 1,441 unobserved encounters remain outside this retrospective comparison. Only Early is available at the first warning. Even membership in the complete sample requires later observations.

## Comparisons

For each selection, fit the east and north displacement on each copy separately. The estimator receives the measured bearings and signed distances, without the true course or imposed shift. Retain the existing rank criterion. A success requires the fitted component across the course to be strictly positive for the rightward copy and strictly negative for the leftward copy. Count an unavailable estimate separately and retain it in the denominator. At rank two, verify both signs against the same selection's unshifted projection $e$ and the strict criterion $|e|<25$ m.

* The primary difference is **Spread minus Early**, in percentage points of complete replays. Also give Spread minus Late and All minus Spread. Count transitions into and out of success. Reconcile Early and All with the earlier paired counts. Report the mean number of pairs and elapsed time between first and last selected scheduled receipts. These are receiver schedule times, not exposure times.
* Report the primary difference within each value of $k$ and by passage. Give its range omitting one passage at a time, the equally weighted mean of passage differences and the number of positive passage differences. These are descriptive checks on the sample. Histories and recordings share trajectories and images.
* Inspect sensitivity to the particular intermediate ranks by evaluating every selection of $k$ pairs containing the two endpoints. Average the binary success over the $\binom{n-2}{k-2}$ choices **within each replay first**. Report the mean of those fractions and the numbers of replays succeeding for all, some or none of their choices. Count any unavailable fits. Each replay receives the same weight, irrespective of how many choices it permits.

## Reproducibility and limits

Check every admissible receipt mask, ties, different amounts of packet loss, rank loss and zero components. Before interpretation verify the frequencies independently by solving the bearing equations in the unshifted stream. Release only aggregate counts, durations and a calculation from these summaries.

The comparison changes the times at which the aircraft is viewed, the angular separation of the bearings, the correlation of the retained report errors and which optical errors enter the fit. It cannot attribute a change to any one of these mechanisms. A higher success fraction at fixed count need not imply a better real-time warning policy, accurate range, successful aircraft association or identification of the cause.
