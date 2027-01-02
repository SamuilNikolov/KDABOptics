# Sensitivity to the direction used for a 25 m shift

The [simulation](REPORT_PROJECTION.md) uses each aircraft's true horizontal course. The proposed [rooftop comparison](ROOFTOP_PROJECTION.md#comparing-directions) would instead use a reported direction. What changes if the horizontal axes used to impose the displacement are rotated? The original counts of 920 forward and 10,346 rightward gains are known. This is a supplementary analysis of existing measurements.

## Fixed inputs

Use the 55 Guarded recordings from nine simulated development passages, 96 report histories per recording and three scheduled windows per history. Keep the nominal 1 Hz shared-age comparison, including the estimate from other aircraft, fixed report errors and loss, selected tracks, frame choices, anchors, unshifted positions and threshold of five. Recover the original three scores and report masks from the stored observations before interpreting any rotation.

For horizontal unit course $\mathbf t=(t_E,t_N)$ in east and north coordinates, set $\mathbf r=(t_N,-t_E)$. At each update rotate both axes by the same angle $\alpha$ measured clockwise from the true course. Use

$$
\mathbf t_\alpha=\mathbf t\cos\alpha+\mathbf r\sin\alpha,\qquad
\mathbf r_\alpha=\mathbf r\cos\alpha-\mathbf t\sin\alpha .
$$

Apply 25 m along each rotated axis separately at fixed height. Evaluate $0^\circ$ and both signs of $1^\circ$, $2^\circ$, $5^\circ$ and $10^\circ$. Each angle stays fixed over the full comparison. Report both signs at each magnitude. These offsets include angles comparable to the original viewing angles of 5.16 to 12.39 degrees. The grid carries no probability weights. Check the orthogonality, sign and length of the new axes and verify the projections independently.

## Comparison

1. Count all 15,840 scheduled windows. For each angle require the same contributing reports as the original and at least two reports per score. Record any change of membership or availability separately.
2. Compare directions on the intersection of these matched windows across the entire grid. Count control warnings first, then restrict to quiet originals. On that same set report gains for both shifts, retaining, losing or adding warnings relative to zero rotation. Count the windows in which each shift warns at all nine angles and at any angle.
3. Use the difference between rightward and forward gains per scheduled window as the primary contrast. Give the same contrast per common quiet window. Average scheduled contrasts equally over the nine passages, record the sign within each passage and repeat the pooled calculation omitting each passage in turn. Keep a passage with no common quiet windows in the scheduled comparison.
4. Publish only aggregate frequencies. Verify the zero-angle totals against [the original comparison](metrics/projection_recorded.csv). Reconstruct the totals and all changes independently from the public counts. No trajectory, timestamp, recording name or other individual record enters the public files.

A common offset in the direction of an imposed displacement differs from a rotation of the camera or an error in the original aircraft position. This experiment does not estimate errors in reported ground track, heading, wind or navigation. The grid gives no bound between tested angles. The nine passages share motion with detector development and the repeated histories reuse their images.
