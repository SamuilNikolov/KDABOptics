# How close was the exposure to the reported position in time?

**Of 37,823 matched requests, 37,630 selected an exposure within 25 ms of the requested time. Only 10,100 were within 25 ms of the epoch represented by the position.** The mean absolute error was 8.87 ms relative to the request and 57.46 ms relative to the simulated measurement epoch. The difference matters when assessing a camera timing budget. Even exact exposure timestamps cannot determine the age of an incoming report.

[Audit plan](PROJECTION_CLOCK_PLAN.md) · [Eight aggregate rows](metrics/projection_clock_audit.csv) · [Reconstruction](../airwatch/projection_clock_audit.py) · [Tests](../airwatch/test_projection_clock_audit.py)

## What supplied the age estimate?

The [rendered comparison](REPORT_PROJECTION.md) selected the target track from a single camera. The common age estimate came from [separate simulated turns](LAG_POOL.md) with analytical stereo observations. All targets and donors had a 500 ms nominal delay. No report or optical observation of the aircraft under test entered its estimate. The calculation assumed that calibration preceded the target passage and that the common delay did not drift.

Each of five simulated aircraft supplied two turns. A quadratic fit to the preceding four seconds of stereo positions gave horizontal position and velocity at 10 Hz. We tested delay candidates from −1.0 to +1.5 s in 100 ms increments. For each of the first eight scheduled 1 Hz donor receipts, we compared the reported position and velocity with the fitted state at receipt minus candidate delay. Each candidate used the same available receipts. Four or more spanning at least 4 s were required. The root mean square deviation of optical velocity from its mean at receipt had to reach 3 m/s.

For each candidate, subtract the mean horizontal position residual within the turn. Divide the resulting position residuals by 3 m and the uncentered velocity residuals by 1 m/s. Minimize the mean sum of their squared norms, choosing the smaller delay on a tie. After excluding both turns of the target aircraft, average the available choices per remaining aircraft and take the median across at least three aircraft. These two averages can give 25 ms increments on a 100 ms search grid. The spacing does not measure estimation accuracy.

Each turn paired six optical noise realizations with 16 simulated report histories. The same 96 indices were used across turns. Donor pools overlap across target exclusions. Repeated passages of an aircraft use the same correction at a given index. Their packet errors, losses and jitter have separate draws. All recordings of a passage reuse its report histories.

## From analytical stereo observations to 480 corrections

The calibration used ten turns of the five simulated aircraft, separate from the 55 target recordings. Each turn supplied a 20 s interval sampled at 30 Hz including both endpoints. Two fixed rectilinear cameras, each 3840 × 2160 with a horizontal field of view of 24°, were separated by 250 m horizontally and 60 m vertically. Both pointed at the simulated aircraft position at the turn midpoint. This framing and the correspondence of observations between cameras were given. No detector, image degradation or competing aircraft entered the calibration.

For each projected point we added independent zero-mean Gaussian errors with a standard deviation of 0.5 pixel per coordinate at both cameras. Both exposures had the same time and the calibration was exact. We intersected the two [rays](../airwatch/pair_motion.py) by taking the midpoint of the shortest segment between them. The closest points had to lie forward of both cameras. The acute angle between the lines had to reach 1°. Their separation could be at most the greater of 3 m and 0.002 times the shorter distance from camera to closest point. Both ideal and perturbed projections had to be visible.

At 10 Hz from 8 s before to 8 s after the midpoint, we fitted a [quadratic](../airwatch/turn_fit.py) in each spatial coordinate to the preceding 4 s including the current observation. Of 121 possible times at least 48 had to supply positions, including the current one and at least one 2 s or more in the past. We used the fitted position and derivative at the right endpoint. The 90th percentile of three-dimensional residual length could not exceed 15 m, speed could not exceed 110 m/s and absolute vertical speed could not exceed 12 m/s. Only the horizontal components entered the time comparison.

The [calibration reports](../airwatch/lag_simulation.py) used a nominal 500 ms age. We perturbed the represented time uniformly by up to 50 ms in either direction and interpolated simulated position and velocity on the 10 Hz grid. Position errors were Gaussian with 3 m standard deviation on each horizontal axis and lag-one correlation 0.9 to the fifth power. Velocity errors were independent Gaussian draws with 1 m/s standard deviation on each axis. Loss was independent with probability 0.15. The first eight scheduled receipts were 1 s apart, starting 6 s before the turn midpoint. Only these eight entered the search. No imposed displacement entered the calibration.

| Stage | Opportunities | Retained | Exclusions |
|---|---:|---:|---|
| Stereo observations, 10 turns × 6 draws × 601 times | 36,060 | 32,267 | 3,793 outside the joint image support |
| Quadratic fits, 10 × 6 × 161 | 9,660 | 6,834 | 534 missing current observations, 276 too few points, 84 too short a span, 1,932 excessive residuals |
| Turn estimates, 10 × 6 × 16 | 960 | 642 | 300 too few common receipts and 18 too short a span |
| Aircraft with at least one turn estimate, 5 × 96 | 480 | 474 | 6 without either turn |
| Corrections after excluding each target, 5 × 96 | 480 | 480 | None |

Of the 474 available aircraft estimates, 306 used one turn and 168 used both. The six missing aircraft estimates each removed one contributor in four target exclusions. Thus 24 corrections used three aircraft and 456 used four. The complete set of 480 corrections depended on pooling incomplete observations. It gives no assurance that other aircraft in a field session will share a delay, make suitable turns or be observable by two synchronized cameras.

[Counts](metrics/projection_donor.csv) · [Input reconstruction](../airwatch/projection_donor.py) · [Checks](../airwatch/test_projection_donor.py) · [Stereo fits](metrics/turns.csv) · [Turn eligibility](metrics/lag_motion.csv) · [Pooling](metrics/lag_pool.csv)

~~~text
python -B -S -m airwatch.projection_donor
python -B -S -m unittest airwatch.test_projection_donor
python -B -m airwatch.projection_donor --archives ARCHIVE_DIRECTORY
~~~

The first two commands use only public aggregate files. The optional last command needs the original circuits, project dependencies and five private archives listed below. It checks source and trajectory file hashes, regenerates the noisy observations and calibration reports, verifies the stored fit states and delay choices, then traces the assigned corrections to the eight public timing rows. The [ten additional paths](VIEW_GEOMETRY.md) have a separate purpose and use no estimates from these turns.

The [omission experiment](PROJECTION_OMIT.md) holds these turn choices fixed and omits each of the four candidate aircraft after excluding the target. It reports both missing corrections and paired changes in error.

## Three ways of counting the estimates

The error in this table is the estimated age minus 500 ms. No correction was missing. The first row counts each target exclusion and draw once. The last two change the weights on the same estimates.

| Counting unit | Count | Signed mean (ms) | Mean absolute (ms) | Within 25 ms | Within 100 ms |
|---|---:|---:|---:|---:|---:|
| Excluded aircraft and draw | 480 | −10.99 | 53.70 | 166 | 454 |
| Passage and history | 864 | −12.12 | 54.02 | 299 | 816 |
| Recording and history | 5,280 | −12.24 | 53.72 | 1,815 | 5,000 |

The 95th percentile of absolute error was 125 ms under each weighting. The mean absolute error of 53.81 ms in the [original transfer experiment](LAG_POOL.md) used 768 usable turn comparisons. That population differs from all three rows above.

## What was the effective timing error?

The target measurement epoch was receipt minus 500 ms plus uniform epoch jitter. The image request was receipt minus estimated age. Positive total error means the selected image was later than the represented position. All rows use the same 37,823 matches out of 63,360 scheduled report slots before checking projection bounds or requiring two reports per window. An exposure can occur in multiple histories.

| Time difference | Signed mean (ms) | Mean absolute (ms) | RMS (ms) | 95th percentile of magnitude (ms) |
|---|---:|---:|---:|---:|
| Nominal age minus estimate | 11.76 | 53.15 | 65.96 | 125.00 |
| Negative epoch jitter | −0.03 | 25.17 | 29.07 | 47.73 |
| Selected exposure minus request | −5.62 | 8.87 | 11.51 | 16.67 |
| Exposure minus measurement epoch | 6.11 | 57.46 | 70.78 | 137.71 |
| Same exposure with 100 ms extra age | 106.11 | 109.94 | 127.41 | 224.53 |

The first three differences sum to the fourth for each match. Only their signed means add directly. The final row moves each represented epoch 100 ms earlier while leaving every exposure unchanged. The fraction within 100 ms fell from 31,474/37,823 (83.21%) to 17,136/37,823 (45.31%). This is a prescribed change to the simulated reports. It does not show that the monitor estimated the hidden delay.

These are exposure comparisons on the nine development passages. They exclude unmatched requests and say nothing about timestamp accuracy in a real camera. The [proposed rooftop protocol](ROOFTOP_VALIDATION.md) requires independent information about both camera timing and report age. The [ten analytical paths](VIEW_GEOMETRY.md) used a fixed 500 ms correction throughout the nominal and older comparisons.

## Reproduction

With Python 3.11 or later and NumPy, run the following from the repository root.

~~~powershell
python -B -m unittest airwatch.test_projection_clock_audit airwatch.test_lag_motion airwatch.test_lag_pool airwatch.test_pixel_clock airwatch.test_report_projection
python -B -m airwatch.projection_clock_audit ARCHIVE_DIRECTORY
~~~

The first command checks the arithmetic, boundary cases and agreement with the public [exposure count](PROJECTION_FRAME_TIE.md). The second needs the private v1 turn, lag-motion, lag-pool, pixel-clock and report-projection SQLite archives. It verifies the recorded links among archives, recomputes delay choices from stored optical fits and donor reports, reconstructs the median without the original pooling function and checks the assigned correction before matching images. It verifies each exposure and exclusion code at both ages, then compares the eight summaries to the public CSV. No individual records are exported. The public aggregates alone cannot reconstruct these assignments.
