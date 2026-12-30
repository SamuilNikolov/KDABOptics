# Can even a known flight path separate delay from displacement?

**Given a choice between 100 ms of added report age and the original reports, an ideal observer was correct with probability 91.14%. Against a rearward shift proportional to the aircraft's speed, the probability was 50.56%.** With two equally likely alternatives, guessing gives 50%. The calculation uses one sequence of noisy simulated positions, the exact flight path, and the specified error model. It assumes no independent timestamp revealing the delay.

[Plan](PROJECTION_IDEAL_PLAN.md) · [Aggregate data](metrics/projection_ideal.csv) · [Calculation](../airwatch/projection_ideal.py) · [Replay](../airwatch/projection_ideal_study.py) · [Tests](../airwatch/test_projection_ideal.py)

## Two different questions about the same reported position

The [camera comparison](PROJECTION_AGE_EQUIVALENCE.md) exchanged an extra 100 ms of age for a rearward shift equal to the horizontal distance traveled in 100 ms at the original instantaneous speed. Only five of 11,102 binary image decisions changed. A threshold can conceal differences in the underlying measurements. We therefore also considered an observer who could use every received position directly and knew the complete simulated path.

At nominal epoch $t_i$, including the original jitter, the delayed mean is the true position at $t_i-h$. Its competitor is the position at $t_i$ with one of four horizontal changes. These are zero, $-h\mathbf v_{H,i}$, a rearward distance of $70h$ metres for $h$ in seconds, and a rearward distance of 25 m. The latter two use the direction of the original horizontal velocity. All competitors keep the original height. Each comparison gives the observer just one realization from one of the two models.

For level flight at constant velocity, the delayed position and the speed-dependent alternative coincide. Acceleration, turning and vertical motion can separate them. A constant 7 m shift coincides with 100 ms of travel at 70 m/s in the horizontal plane. At a different speed the hypotheses can be much more distinct.

## Probability of a correct forced choice

Each entry is a percentage averaged over the specified schedules, with simulated loss and all three position coordinates. The comparison uses the delayed trajectory in every row. The columns count scheduled receipts at 1 Hz.

| Extra age | Competing report at the original epoch | Four | Twelve |
|---|---|---:|---:|
| 100 ms | Original | 83.14 | 91.14 |
| 100 ms | Rearward by speed times 0.1 s | 50.25 | 50.56 |
| 100 ms | Rearward by 7 m | 68.12 | 75.31 |
| 100 ms | Rearward by 25 m | 99.94 | >99.99 |
| 500 ms | Original | 99.89 | >99.99 |
| 500 ms | Rearward by speed times 0.5 s | 52.03 | 53.72 |
| 500 ms | Rearward by 35 m | 87.55 | 93.79 |
| 500 ms | Rearward by 25 m | 94.30 | 99.41 |

At 100 ms the twelve-receipt comparison with the speed-dependent shift gave 50.077% using horizontal coordinates alone. Adding height raised the result by 0.483 percentage points. Retaining all twelve positions with all three coordinates would add a further 0.036 points. The analogous gains for 500 ms were 1.800 and 0.141 points. The calculation does not predict the accuracy of measuring altitude from a camera.

| Twelve scheduled receipts, 100 ms | Mean correct, % | Across passages | Omit one passage | Omit one aircraft seed |
|---|---:|---:|---:|---:|
| Original | 91.14 | 81.24–98.61 | 90.20–92.37 | 89.08–92.78 |
| Speed-dependent rearward shift | 50.56 | 50.10–51.13 | 50.49–50.62 | 50.46–50.68 |
| Fixed 7 m rearward shift | 75.31 | 54.33–91.24 | 73.32–77.93 | 71.55–80.42 |

We retained the original 96 jitter and loss histories for each of nine trajectories. Repeated camera views and trackers supplied no additional trajectories. There were 8,744 received positions among 10,368 scheduled. The 2,592 four-receipt sequences included three empty sequences and 39 singletons. Empty sequences had success probability one half. All 864 twelve-receipt sequences had at least two reports. We imposed no image coverage or quiet-control condition. Omission ranges describe the particular simulation panel.

## Calculation

Stack the difference between the two known mean position sequences in $\Delta$ using the received indices. For scheduled indices $i,j$ the covariance block is

$$
\Sigma_{ij}=\rho^{|i-j|}\operatorname{diag}(3^2,3^2,5^2)\ \mathrm{m}^2,\qquad \rho=0.9^5 .
$$

Omit the third coordinate for the horizontal comparison. Each hypothesis has the same covariance. Whitening the positions and subtracting the midpoint of the two means leaves opposite means separated by $D=\sqrt{\Delta^\mathsf{T}\Sigma^{-1}\Delta}$. Projecting onto the line between them gives unit variance and means $-D/2$ and $D/2$. For equal priors the minimum-error boundary is zero. The probability of a correct decision is $\Phi(D/2)$, where $\Phi$ denotes the standard normal distribution function. The case $D=0$ gives chance performance by symmetry. This is the binary Gaussian calculation in [Forney, Section 5.2.1, Eq. (5.3)](https://ocw.mit.edu/courses/6-451-principles-of-digital-communication-ii-spring-2005/9c669af76ebf74ffe46645541f1ff6b3_chap_5.pdf#page=7) applied after whitening.

For each coordinate, divide the mean differences by its error standard deviation to obtain $z_i$. Add the first received value squared to $D^2$. For each later received value with preceding received index $j$, add

$$
\frac{(z_i-\rho^{i-j}z_j)^2}{1-\rho^{2(i-j)}} .
$$

This retains the scheduled gaps between observations. We reset at the start of each independent calculation. The longer calculation uses the complete sequence, including correlation across the shorter window boundaries. We averaged conditional probabilities over the schedules. The Gaussian position errors are integrated out. The original noisy reports only verify the inputs.

## Interpretation for the rooftop experiment

These values describe an optimal forced choice under the stated simulation model. The same aircraft flies the same trajectory under either hypothesis, so the images supply no further evidence once that trajectory is known exactly. With an unknown trajectory, the images can help establish it. Information about the actual epoch represented by a position, a different error law, other telemetry, or different prior odds would change the experiment. No restriction on a classifier with such information follows here.

The observer can often distinguish the delayed stream from the original one even when the cause of the apparent lag remains ambiguous. The 25 m comparison illustrates the importance of specifying the competing offset. Its large separation under this model is compatible with weak image response to 25 m along the viewing direction. An observer given the exact path has information the rooftop camera lacks. No probability in this calculation measures spoofing detection on real aircraft.

## Verification

```powershell
python -B -m unittest airwatch.test_projection_ideal
python -B -m airwatch.projection_ideal_study Results/age-equivalence.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/ideal.sqlite Results/projection_ideal.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay requires the private inputs and fresh outputs. It verifies all trajectory copies and both delayed report streams. It preserves epochs, seeds, packet losses, mean differences, distances and conditional error probabilities locally. A separate calculation regenerated schedules, solved the full covariance systems and integrated Gaussian tails by quadrature. It reproduced 110,592 distances and probabilities and 2,240 public fields across 64 rows. Maximum absolute differences were below 0.000000001.

The public `mean_error` is a probability, retained even when the rounded percentage correct approaches 100. The `height_gain_pp` fields measure the improvement from including height at the indicated schedule. The `restore_gain_pp` fields measure the improvement from restoring lost reports at the indicated coordinate choice. The gains repeat across the respective paired rows. The `at_70_mps` condition uses 7 m at 100 ms and 35 m at 500 ms.
