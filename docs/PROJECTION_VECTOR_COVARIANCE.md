# When an independence assumption makes the uncertainty ellipse too small

**With measured bearings, 191 of 3,445 unshifted estimates fell outside the nominal 95% ellipse using the simulated correlation. Assuming independent reports placed 1,114 outside.** The fitted displacements and their errors were identical in these two calculations. Only the predicted uncertainty changed.

[Plan](PROJECTION_VECTOR_COVARIANCE_PLAN.md) · [Results](metrics/projection_vector_covariance.csv) · [Calculation](../airwatch/projection_vector_covariance.py) · [Replay](../airwatch/projection_vector_covariance_study.py) · [Tests](../airwatch/test_projection_vector_covariance.py)

## What is inside the ellipse?

The [constant-vector fit](PROJECTION_VECTOR.md) uses the horizontal normal $a_i=(b_{N,i},-b_{E,i})$ to each observed bearing. For a fixed bearing, the simulated horizontal position error $\epsilon_i$ contributes $a_i\epsilon_i$ meters to the signed distance. Stacking the normals as rows of $A$ gives a distance vector $z$. The ordinary estimate is $Gz$ with $G=(A^\mathsf{T}A)^{-1}A^\mathsf{T}$ on a rank-two design.

The [report generator](../airwatch/pixel_clock.py) draws independent east and north errors with standard deviation $\sigma=3$ m in each component and lag-one correlation $\rho=0.9^5=0.59049$ within each component. The covariance of the distance errors and the resulting covariance of the estimate are

$$
K_{ij}=\sigma^2 \rho^{|i-j|}a_i a_j^\mathsf{T}, \qquad C=GKG^\mathsf{T}.
$$

The indices count scheduled seconds. If the middle packet of three is lost, the first and third position errors have correlation $\rho^2$. The alternative independence calculation sets $\rho=0$ in the uncertainty calculation alone. Generalized least squares first whitens the observations and design using $K$, changing the point estimate as well.

For a centered bivariate Gaussian, the squared distance $d^\mathsf{T} C^{-1}d$ of a draw $d$ has the sum-of-squares distribution of two independent standard normals. The probability of exceeding $x$ is $\exp(-x/2)$. We used $-2\ln(0.05)$ as the boundary. The ellipse represents simulated report error at fixed bearings and report indices. It omits errors in image position, calibration, timing and association. An estimate outside this ellipse is a diagnostic outcome separate from the primary image warning.

## Applying the same reports to two sets of bearings

Guarded with shared timing had 3,445 complete unshifted replays among 5,280 scheduled. The other 394 partial and 1,441 empty replays remained outside the fit. All complete histories retained rank two. The [exact bearings](PROJECTION_VECTOR_LIMITS.md) refer to the true measurement epochs. Both sets used the same packets. Predicted standard deviations are medians over histories in meters, resolved along and across the mean true bearing. The error column is the observed median vector length in meters.

| Bearings | Fit and covariance | Along SD | Across SD | Error | Outside |
|---|---|---:|---:|---:|---:|
| Exact | Ordinary, simulated correlation | 101.91 | 1.60 | 71.59 | 157 (4.56%) |
| Exact | Ordinary, independent | 74.34 | 0.95 | 71.59 | 1,014 (29.43%) |
| Exact | Generalized, simulated correlation | 97.02 | 1.55 | 71.01 | 121 (3.51%) |
| Measured | Ordinary, simulated correlation | 102.27 | 1.60 | 72.65 | 191 (5.54%) |
| Measured | Ordinary, independent | 74.41 | 0.95 | 72.65 | 1,114 (32.34%) |
| Measured | Generalized, simulated correlation | 97.49 | 1.55 | 72.85 | 185 (5.37%) |

Assuming independence moved 923 measured estimates outside the ellipse and none inside. The same change with exact bearings moved 857 outside and none inside. The poor coverage under independence thus occurred even without optical or timing errors in the fit.

| Omit one group, ordinary fit with measured bearings | Simulated correlation | Independent |
|---|---:|---:|
| One of nine passages | 5.16–5.83% | 31.15–33.46% |
| One of five aircraft seeds | 5.38–5.73% | 31.55–32.79% |

The repeated measurements reuse motion, images and report histories. These ranges are sensitivity checks. The closeness of one fraction to 5% cannot establish calibration on independent flights. The assumed correlation is a simulation input. No field value was estimated.

## Does changing the fit help?

With measured bearings the generalized fit decreased absolute error in 1,749 histories and increased it in 1,696. The median paired change was −0.45 m. The two separate medians moved in the opposite direction. Omitting one passage gave paired median changes from −1.76 to +0.20 m. The ellipse classification changed in both directions, with 35 newly outside and 41 moving inside.

The generalized fit gave a smaller predicted standard deviation along the bearing but left a large uncertainty in that direction. There is little evidence on this panel for a substantial improvement in absolute displacement accuracy. A further limitation is evident when using receipt time directly. With measured points, 1,545 of 3,446 ordinary fits (44.83%) exceeded the correlated ellipse. The receipt-time comparison used its own available reports and exposures. This is a separate descriptive result.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_vector_covariance
python -B -m airwatch.projection_vector_covariance_study Results/limits.sqlite Results/bearing.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/covariance.sqlite Results/projection_vector_covariance.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The study requires four private archives and fresh output paths. It regenerates and checks the original packet errors. The local estimates retain the east and north components, three unique covariance entries, two directional standard deviations, squared distance and masks with links to the parent fits. Missing slots remain in the scheduled timeline. The public columns `new`, `cleared` and paired errors compare each row against ordinary least squares with the specified correlation on the same bearings. The column `paired` requires all three fits.

An independent calculation expanded the position errors into their original innovations. It used eigenvector whitening, QR solutions and the independent innovation coordinates to check squared distances. All 253,440 slots including absent outcomes and 1,536 fields in 48 aggregate rows agreed within numerical tolerance. The largest disagreement in squared distance was below one ten-millionth. No estimate lay within 0.00019 of the boundary.
