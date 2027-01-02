# Warning persistence between the sampled course angles

**Of 920 new forward warnings at the true course, 58 persisted for every common rotation from −10° to +10°.** The [nine sampled angles](PROJECTION_COURSE.md) retained 59. One of these windows had a quiet score between samples. All 10,346 new rightward warnings persisted over the full interval.

[Analysis plan](PROJECTION_COURSE_INTERVAL_PLAN.md) · [Aggregate frequencies](metrics/projection_course_interval.csv) · [Calculation](../airwatch/projection_course_interval.py) · [Tests](../airwatch/test_projection_course_interval.py)

## What the counts mean

The original 15,840 scheduled windows yielded 11,102 usable controls, of which 756 warned. We held the unshifted positions and the selected image observations fixed. Among the 10,346 quiet controls, a 25 m shift forward produced 920 warnings and a 25 m shift to the right produced 10,346. These are the two starting sets. Each angle rotates the imposed displacement relative to the instantaneous horizontal course by the same amount at every report in a window.

| Half span (°) | Forward on grid | Forward throughout | Forward with quiet score | Missed by grid | Right throughout |
|---:|---:|---:|---:|---:|---:|
| 1 | 732 | 732 | 188 | 0 | 10,346 |
| 2 | 593 | 593 | 327 | 0 | 10,346 |
| 5 | 318 | 318 | 602 | 0 | 10,346 |
| 10 | 59 | 58 | 862 | 1 | 10,346 |

Each row covers the closed interval from the negative to the positive half span. The grid uses zero and every tested angle inside that interval, including both endpoints. **Missed by grid** counts windows that warned at all sampled angles but had a quiet score somewhere in the interval. These are included among windows with a quiet score. No comparison in either starting set lost a contributing report or remained unresolved.

The nested counts concern the original gains. An initially quiet shifted window may warn after rotation. The [full sampled comparison](PROJECTION_COURSE.md#which-windows-changed) also reports these additions. For example, rotating the forward displacement 1° clockwise added 190 warnings and removed 28. Restricting attention to the net increase would miss the latter group.

## Checking every angle

The [derivation](PROJECTION_COURSE_INTERVAL_PLAN.md#bounding-the-score) uses $t=\tan(\alpha/2)$ and positive depth to bound the perspective projection by three control points on each subinterval. This holds for the fixed rectilinear camera. The check requires all three points to lie inside both the rectangular image and the circular aperture. If an enclosure extends outside the image, the program subdivides. Only an actual projected point outside the image at an admissible angle establishes loss of support.

For each coordinate, subtract the measured anchor from the lower and upper projected pixel bounds and sum over the contributing reports. The resulting rectangle contains the sum of residuals at every angle in the subinterval. Let $d_{\min}$ and $d_{\max}$ be the nearest and farthest distances from the origin to that rectangle. With $n$ contributing reports, focal length $f$ in pixels and score $S$ in Eq. (4),

$$
\frac{1000 d_{\min}}{nf} \le S \le \frac{1000 d_{\max}}{nf}.
$$

A lower bound of at least five establishes a warning. An upper bound strictly below five on a subinterval containing an admissible angle establishes a quiet example. The search continues to check visibility even after finding a quiet example. Every other case requires subdivision. The limit is 24 bisections along a branch or 4,096 interval checks per window and span. A proof on a larger span also holds on each smaller span.

The implementation converts stored binary inputs to exact integer multiples of $2^{-150}$ and rejects values that cannot be represented this way. It uses integer arithmetic for the quadratic coefficients and rounds projected pixel bounds outward. The endpoint calculation brackets $\pi$ using $16\arctan(1/5)-4\arctan(1/239)$ and alternating series. The tangent addition formula gives $\tan(4\arctan(1/5))=120/119$. Subtracting $\arctan(1/239)$ gives an angle in the first quadrant with tangent one. Sine and cosine series then bound the half-angle tangent on a grid with spacing $10^{-14}$. Proofs use the outer interval, while examples of failure must lie in the inner interval.

The bounds apply to stored camera parameters, measurements and course vectors in this simulation. They do not cover uncertainty in optical alignment, timing, aircraft association or position. The rotation is common within a window. Errors that differ from one report to the next would require a different calculation.

## Reproduction

~~~text
python -B -S -m airwatch.projection_course_interval
python -B -S -m unittest airwatch.test_projection_course_interval airwatch.test_projection_course
~~~

The public [frequencies](metrics/projection_course_interval.csv) give the direction, the nine decisions in ascending angle order, the four interval results in increasing span order and the window count. **W** means a warning throughout, **Q** a verified quiet score, **O** a change of support and **?** unresolved. The public calculation reconciles the frequencies against all baseline gains and sampled decisions. The tests include cancellation, threshold equality, an inconclusive enclosure, a point outside the image and a constructed window that warns at every grid point but fails inside the interval.

The private replay requires the original simulation archives. It verifies the original masks, reproduces the nine-angle decision frequencies from the stored projections and observations, and checks the four interval results against the public file. A separate numerical check sampled the forward gains every 0.125° with the original lens routine and found the same counts. The interval calculation supplies the bound between samples.

~~~text
python -B -S -m airwatch.projection_course_interval --archives ARCHIVE_DIRECTORY
~~~
