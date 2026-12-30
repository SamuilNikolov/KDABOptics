# Signed displacement perpendicular to the horizontal camera bearing

**KD-547, 30 December 2026.** This secondary analysis follows the [image-plane results](REPORT_PROJECTION.md). It asks how much of a known horizontal shift is recoverable in metres on these particular approaches and departures. Sign, direction and warning frequency on this panel have already been studied. No new evaluation flight is implied.

## Observable

A measured image point gives a horizontal direction b from the camera, normalized in east and north coordinates. Its right normal is n = (b north, −b east). With horizontal report position p and camera location c, the signed distance from the reported point to the vertical plane through the bearing is

```text
z = n · (p − c).
```

This quantity needs neither a range estimate from the camera nor a reported altitude. Existing window membership still depends on projecting the three-dimensional reports. A target anywhere along the observed ray gives the same bearing.

Use the original primary four-report mask, requiring two or more valid pairs. Compute the mean of z on that mask. Orient the sign using only the horizontal displacement between the first and last included reports dotted with the mean of the corresponding unit bearings over all included pairs. Keep the sign if receding and reverse it if approaching. Withhold the estimate for an undefined bearing or zero dot product. Do not select or correct a track using report position, simulated course, type, or displacement label. No new warning rule.

## Estimands

* Primary summary uses Guarded with the shared timing correction. For each of −25 m and +25 m rightward, compare the signed estimate with the injected horizontal offset. Report scheduled, usable and correctly signed counts, median signed and median absolute error, 90th percentile absolute error, and mean absolute error. Keep errors from the unshifted replay. For ±25 m along-track injections use zero as the intended lateral component. Nonzero values show potential cross-axis response.
* A rightward offset contributes its projection onto the bearing normal. Its magnitude need not equal the report's cross-track error. An along-track offset can contribute too. Retain the paired change in estimate relative to the control on identical masks. Record sign-convention reversals. Neither this paired change nor the known input direction would be available from one live observation.
* Repeat across both optical profiles and the four recorded timing settings. Compute the mean absolute error within each of the nine passages with support and average them equally. Report the limits after omitting one contributing passage. Preserve zero-support passages and the number represented. Keep the original withheld outcomes. Windows, weather settings and simulated packet draws do not represent independent flights.
* Check the original masks, sign convention for receding and approaching movement, invariance to horizontal movement along a ray when membership and orientation are fixed, incomplete windows and zero radial motion. Independently reconstruct the calculation using azimuth and horizontal report range. Retain per-report distances, orientation and membership privately.

The aim is to measure an observable component in the tested geometry. The procedure does not estimate an aircraft's absolute range or resolve a displacement along the line of sight. Its sign convention can be unreliable near a crossing, during a turn, or when consecutive reports are inconsistent. The simulated reports provide local metric positions. A field test still needs calibrated bearings, known timing, and defensible association.
