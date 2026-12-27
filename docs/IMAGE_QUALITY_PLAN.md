# Does timestamp provenance help when a flag is imperfect?

[Evaluation results](IMAGE_QUALITY.md) · Original plan recorded in commit `4bb816d`.

The previous [joint check](IMAGE_JOINT.md) discarded many real shifts while protecting against wrong measurement times. Test a different strategy. Screen every valid camera and velocity pair before selecting the first alert. Ignore timestamps rejected by an independent indication of source quality. Keep the last accepted observation frozen across the gap. The alert cannot inspect later measurements.

## Primary comparison

Use seeds 896000–896119 on the same ten synthetic evaluation views and nine timing profiles. Replace 5% of available position times by the later pulse. Compare a new logistic score with and without an external filter that rejects 99% of replacements and 1% of good timestamps. Keep the same feature weights. Calibrate both rules separately to a maximum of eight false histories per 8,064 calibration controls, counting each history once across clean, 5% substitution, three-second burst and permanent source switch conditions. Train on disjoint timing seeds and training views. Do not fit to evaluation outcomes.

The primary endpoint is the change in supported backward estimates within 5 m per 10,800 shifted histories. Require a correct optical association on both reports, a quiet paired control, and estimate and actual shift both exceeding 10 m in the intended direction. Count all histories including misses. Estimate paired uncertainty using ten groups of 12 timing seeds. Report forward results and false calls alongside the primary outcome. Count the union of false calls across the four calibration challenges on the evaluation histories.

## Stress checks

Explore lesser and greater flag sensitivity, a filter that drops some good timestamps but catches no replacements, a statistical agreement rule, and the previous geometry classifier. Include a 99% calibration used with only 90% effective sensitivity. Test a 600 ms time-base jump separately and paired with substitutions. A source flag does not detect this jump. Compare 10–25, 25–45, 45–65 and 65–120 m injected magnitudes. The simulated quality indicator is an instrumentation requirement, not a claim about data available from a provider.
