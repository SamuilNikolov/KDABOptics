# What time did the selected image represent?

**KD-633.** This retrospective audit separates the uncertainty in a common age correction from the timing error at an individual exposure. The [single-camera results](REPORT_PROJECTION.md), the [earlier calibration experiment](LAG_POOL.md) and the [exposure tie counts](PROJECTION_FRAME_TIE.md) are known. The estimates below describe repeated simulations under a common delay. The target imagery supplies no estimate of report age.

## Reconstruct the correction

1. Recompute the joint horizontal position and velocity fit from the first eight scheduled 1 Hz receipts on each of ten analytical turns. Check the estimated lag index against the stored choice. Use the existing four-second optical fit, turn geometry and unshifted donor reports only.
2. Omit both turns of the target aircraft. Average the available delay choices within each remaining aircraft and take the median across at least three aircraft. Compare with the stored donor groups, calibration and age used by each target history. A missing estimate stays missing.
3. Keep three levels of weighting separate. Count one estimate per target exclusion and draw (5 × 96), one per simulated passage history (9 × 96) and one per recording replay (55 × 96). Reuse changes weights. It supplies no additional independent calibration. Count missing corrections and describe estimated age minus 500 ms at each level.

## Verify the effective alignment

For the primary Guarded profile, reconstruct matches to the selected track using scheduled receipt time minus estimated age. Verify all recorded exposure choices, including abstentions and losses, for the nominal and additional 100 ms conditions. Require the same exposure choices in both. The earlier calculation found 37,823 matches before window screening. Do not select by warning, by projected location or by availability of a second matched report.

For each matched request, subtract the simulated measurement epoch from the selected exposure time. Positive values mean an image later than the represented position. Check the decomposition into 500 ms minus the estimated correction, negative simulated epoch jitter and the observed exposure time minus the requested time. A hidden 100 ms increases the discrepancy by exactly 100 ms. Keep that offset separate from jitter. Report both component and total errors.

Summarize signed mean, mean absolute error, root mean square, 95th percentile of absolute error by linear interpolation, and counts within 25 and 100 ms inclusive. These are descriptive summaries. The 25 ms camera timing allowance does not constrain report age. No independent sampling or field calibration is assumed. Release aggregate values and checks only.
