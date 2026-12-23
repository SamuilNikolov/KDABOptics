# Development plan for rapidly changing measurements

The [first analytical comparison](PASS_RESULTS.md) identified rapid 3 m position errors as a large remaining failure. Keeping the same marginal error while reducing the correlation between consecutive 5 Hz samples made the nine-sample jump estimate much less reliable. A time offset starting at the same instant also confounds a spatial change. The analysis below is separate development work.

## Compare a short average on each side

1. Use only observed times, linked bearings and reported ENU positions relative to one optical center. Break the window when an observation, position or link is lost. The known intervention time never selects a window.
2. At each eligible report compare the latest six samples to the preceding eight. Compute the difference of the **optical residual means** in camera right and up. This measures a change in disagreement, so a constant pre-existing offset can disappear. Keep the level test in parallel.
3. Derive the noise scale using the actual signed contrast weights and packet separations. Include both fast and slow position covariances, and range-dependent persistent optical errors. Simulate controls including changes in timing, turning, noise transitions and combined errors. Track starts and active fractions, including starts attributable to this test alone.
4. A timing change can rotate or shrink an observed displacement. Use the apparent motion in the image and reported scale to estimate a transverse velocity vector. Compare the observed contrast with the entire segment of possible motion during an assumed timing change. Track both the original disagreement and the smallest displacement consistent with this allowance. Report how often a real shift is lost because it is indistinguishable from timing.
5. Measure the earliest causal response. An initially partial window can underestimate a step. Predeclare any additional fixed-delay refinement. A later peak selected using the injected time or magnitude cannot replace the first response.

## Acceptance questions

* Does this add accurate 25 m lateral responses under fast noise? Keep vertical, oblique, gradual and radial changes as separate outcomes.
* How often do clean conditions lose a previously accurate first estimate? Compare per-station gains and losses, even if the net effect looks favorable.
* Do report-only timing jumps or ordinary measurement errors create persistent indications? Compare with the existing 0.5 episodes/hour and 0.1% active-sample development goals.
* Can the same calculation be made online with bounded memory, with a verified match to the analytical comparison?

Select variants on development draws only. A new confirmation requires new measurement seeds, appropriately separated motion samples and a committed test specification. These experiments address disagreement between measurements. They cannot identify a radio interference source.
