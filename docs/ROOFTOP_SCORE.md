# Recomputing a rooftop warning from image coordinates

The [version 3 rehearsal](examples/synthetic_rooftop_score.json) verifies the score in Eq. (4) against the exposures and report updates selected under the [pilot protocol](ROOFTOP_VALIDATION.md). All inputs are constructed. The example exercises the score and membership rules. It does not establish that the camera was calibrated correctly, that the supplied projections came from a common 25 m displacement, or that a warning indicates a navigation fault.

[Calculation](../airwatch/rooftop_score.py) · [Paired review](../airwatch/rooftop_paired.py) · [Tests](../airwatch/test_rooftop_score.py)

For the [version 4 comparison](ROOFTOP_PROJECTION.md), enter the camera, report position and horizontal course. That check derives the two projected points and visibility before applying the same score calculation.

~~~text
python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_score.json
python -B -S -m unittest airwatch.test_rooftop_score airwatch.test_rooftop_track airwatch.test_rooftop_paired
~~~

## Freeze the inputs

The manifest and timing register are unchanged. Only the outcomes file advances to version 3. Start with the [indexed format](ROOFTOP_TRACK.md). Mark the optical entry and select the track without inspecting the radio coordinates. All image coordinates use the same rectified view with square pixels, horizontal axis to the right and vertical axis down. Retain full precision.

* **anchors_px** contains one two-component pixel coordinate per item in **track_frames**, in the same order. Include the selection prefix. This one list supplies both conditions. A frame index refers to the recording, even when the track misses earlier frames.
* **projections_px** contains 12 entries for the receipt intervals ending at seconds 3 through 14. Use null when the timing and track checks leave no eligible frame. Otherwise give the **key** of the last distinct update in the interval, plus **control** and **forward** pixel coordinates. Each coordinate pair represents the projected position under that condition. Use null for an unavailable projection and keep the update key. Retain its reason in the private source log.
* In each condition the mask must include exactly the supplied projections. The checker verifies the report key even if a different update would select the same exposure. Use the same frozen track, recording indices and focal length throughout. Both coordinates and update keys remain private.

## Calculate the score

For $n$ included pairs with projected positions $\mathbf p'_i$ and measured anchors $\mathbf a_i$, sum the signed pixel residuals first. With focal length $f$ in pixels, compute

$$
S^2=\left(\frac{1000}{n f}\right)^2
\left\|\sum_i(\mathbf p'_i-\mathbf a_i)\right\|_2^2.
$$

Fewer than two pairs requires a null score. Otherwise the supplied score must agree with the square root to an absolute tolerance of $10^{-9}$ or relative tolerance of $10^{-12}$. The comparison with five must also agree exactly with $S^2\ge25$. The calculation uses fractions derived from the decimal representations of the parsed numbers. A tolerance on the score cannot excuse a change in the decision.

In the first window the three unshifted residuals are (32, −12), (32, 12) and (32, 0) pixels. Their mean is (32, 0). The displaced residuals average (24, 32). At $f=8{,}000$ pixels the scores are 4 and 5. The second score meets the threshold exactly.

| Window | Control pairs | Forward pairs | Shared pairs | Control score | Forward score | Outcome |
|---|---:|---:|---:|---:|---:|---|
| First | 3 | 3 | 3 | 4 | 5 | Gain |
| Second | 2 | 2 | 2 | 5 | 4 | Loss |
| Third | 3 | 3 | 2 | 4 | 6 | Different reports |

The third comparison cannot count as a gain. The two sets both contain three reports but share only two. The output under **score_support** counts eight pairs in each condition, seven shared pairs and three verified scores per condition. A retained singleton contributes one pair and no score.

These checks concern the nominal frame choices. For uncertainty in the timing, review [possible changes in frame selection](ROOFTOP_INTERVAL.md) separately. Keep field inputs under the ignored Results directory. The command prints only aggregate counts, rates and fixed categories. Review small groups for disclosure risk before sharing.
