# Can an updated fit distinguish the two lateral directions within its uncertainty?

The [follow-up analysis](PROJECTION_VECTOR_FOLLOWUP.md) found the correct sign under both lateral displacements in 3,208 of 3,657 updated fits after 8 s. A point on the correct side of zero can be arbitrarily close to it. This exploratory comparison asks how often the projected intervals lie wholly on their respective sides.

## Population and timing

Keep the same 5,280 simulated replays from 55 recordings of nine development passages. Use the same Guarded image tracks, selected without reported coordinates, and the same age correction, valid pairs and first warnings. Compare the first warning with updates 4 and 8 s later. The recorded windows end at 6, 10 and 14 s. A later update requires a new pair in the preceding window but no repeat warning. Keep all valid pairs through each cutoff, including isolated pairs. Exclude held estimates from the update count. Retain the full schedule as a second denominator.

Use separate fits for the unshifted stream and each shift. Only the evaluator sees the direction and magnitude of the imposed shift and the paired outcomes. Flag unshifted warnings through the relevant cutoff, irrespective of later events.

## Projecting the interval

Use the [report covariance](PROJECTION_VECTOR_COVARIANCE.md) and ordinary least squares fit from Section IV-E. For design $A$ of rank two and gain $G=A^+$, the estimated covariance is $C=GKG^\mathsf T$, with $K_{ij}=9(0.9^5)^{|i-j|}A_i A_j^\mathsf T$ in square meters. Indices are scheduled seconds and preserve gaps.

Let $u$ point to the aircraft's right across the course, $e$ be the unshifted component on $u$ and $w=\sqrt{\lambda u^\mathsf T C u}$ in meters, with $\lambda=-2\ln(0.05)$. This is the projection of the nominal 95% ellipse for a single fixed fit. With the measurements held fixed, the rightward and leftward copies have fitted components $e+25$ and $e-25$. Compare the lower endpoint of the former with zero and the upper endpoint of the latter with zero. Both signs are supported exactly when

$$
e+25-w>0,\quad e-25+w<0
\qquad\Longleftrightarrow\qquad |e|+w<25.
$$

Touching zero fails this test. In contrast, the interval contains its imposed component when $|e|\leq w$, including equality. Correct point signs require $|e|<25$ for both copies. These three criteria answer different questions.

## Counts and checks

* At each delay give the numbers of updated fits, correct paired signs and intervals wholly on their respective sides. Report paired interval support per scheduled replay and per update. Partition the correct paired signs into supported, unable to support both signs because $w\geq25$ m, and unresolved with a smaller half width.
* For each shift separately count projections entirely on the correct side of zero, containing zero or entirely on the wrong side. Count misses of the imposed component and separate updates with a control warning by that cutoff. Reconcile the first projections with the [existing axis comparison](PROJECTION_VECTOR_AXES.md).
* Repeat the joint test with the wider threshold $\lambda=-2\ln(0.05/3)$ used for [three possible cutoffs](PROJECTION_VECTOR_ELLIPSE.md). Record losses of support and any gain in inclusion of the imposed component. Keep the observations fixed. Neither choice accounts for timing, optical error or uncertain association. Neither supplies a field coverage guarantee.
* Report the scheduled change between the first and last checks by passage and its range on omitting each passage. The nine passages share motion with detector development and each recording supports many histories. Treat these differences as descriptive.
* Verify direct interval endpoints against the unshifted calculation, independently solve the equations with actual time gaps and reconcile the same update and control counts. Test equality, rank loss and invariance to later reports. Release only aggregate counts.

Both signs refer to two controlled copies of the same observations. A receiver cannot see both copies or select by the unknown true direction. The comparison evaluates simulated estimates. It cannot serve as a live alarm rule.
