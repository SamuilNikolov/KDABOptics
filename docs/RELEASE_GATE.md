# Deciding when to report a quantitative discrepancy

The [noise replacement controls](SCALE_CHANGES.md) show that several short detectors can be fooled by the same abrupt change in measurement error. Suppressing only the short jump cannot manage the block starts. A large estimated change can also result from a negative pre-change bias followed by a positive post-change bias. Test whether an independently computed *current* disagreement must also be large enough to release a step estimate.

## Proposed development rules

Use Angle60 plus Strict5 as the initial candidate stream, without a jump magnitude floor. Leave sustained two-vote level indications available even if a step cannot be fitted. They protect against persistent changes and a pre-existing offset. Label the level estimate separately and do not treat its rolling mean as the magnitude of an abrupt step. The remaining decisions come from short jumps and block peaks.

At a short indication, fit the last 18 linked samples using [Linked](ONSET_REFIT.md). Define the following two magnitudes.

1. The timing-adjusted magnitude of the optical change is the minimum over ±250 ms of estimated apparent motion.
2. The current disagreement is the norm of the mean of the last three optical residuals in local tangent axes. It cannot use points after the current decision. Use the same velocity segment to test a timing-adjusted version, while retaining the raw version for comparison.

Test individual floors and joint gates, tracking both the reduction in false starts and the loss of correctly quantified small signals. An alert suppressed by a gate can be reported on a later eligible sample. Always count elapsed time from the actual intervention to that later release. Evaluate the current estimate at that release with no use of the truth to set a split or choose a method. Keep historical, synthetic camera and analytical control studies distinct. No claim is made about the physical cause.

Preliminary grid for the additional study

* Baseline Angle60 and Angle60 with Strict5 or Cautious14. Preserve the original outputs as comparisons.
* On short indications with an 18-sample linked history, test 12, 15, 18 and 21 m timing-adjusted change floors alone, and the same four on the current disagreement alone. Include paired 12+12, 15+12 and 15+15 m floors. Compare current magnitude both with and without timing adjustment.
* Compare the same kinds of measures with Cautious14 if computationally practical. If neither branch can retain sensitivity with acceptable control episodes, treat a smaller unexplained discrepancy as provisional evidence only. No eligible visual state means abstention.
* Record episode starts and active fractions for every condition, including independent reset controls. Keep separate metrics for weak 10–15 m, target 25 m, large and radial-only shifts. Confirm the ranking on new data only after selecting a specific rule, locking its protocol and recording all failed screens.
