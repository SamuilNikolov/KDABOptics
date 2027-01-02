# Are two fixed exposure choices sufficient for a stable warning?

This is a retrospective analysis of the [common offset replay](PROJECTION_RETIMING.md). The zero and ±25 ms counts, the [exact tie comparison](PROJECTION_FRAME_TIE.md) and a [constructed counterexample](ROOFTOP_EPOCH.md#two-stable-pairs-can-accompany-a-change-in-the-warning) are already known. Fix the following cross-tabulation before looking at its counts.

## Population and decision

Use the 55 Guarded recordings, nine simulated development passages, 96 histories per recording and three nonoverlapping windows per history under shared timing. Keep all 15,840 scheduled windows in each comparison. Retain the original track, per-report visibility, receipt, loss, position, calibration and warning threshold. Apply the same shift to all requested exposure times in the original and displaced streams. Never choose a shift by comparing residuals.

Evaluate the unshifted warning and new warnings for 25 m forward, rearward, rightward and leftward. At each offset, a new warning needs at least two reports, the same report membership in both streams, a quiet control and a displaced score of at least five. A missing decision is distinct from a quiet decision.

## Time intervals

Use closed symmetric intervals with radii 0, 1, 10, 20 and 25 ms. These span every open region of the simulated timing grid as well as the original bounds. At 240 ticks/s the only possible changes are at even ticks. Include each even tick in the interval and a representative odd tick for each open region it intersects. A representative may lie beyond the interval but has the same assignments as its interior. In particular any positive radius below 1/120 s tests the exact zero boundaries and both one-sided limits. An endpoint exactly on a boundary includes that boundary without the region beyond. Verify the grid against a direct interval enumeration on generated frame schedules.

## Counts and checks

Start with warnings present at zero. Count a pair as fixed only if the same report contributes with the identical frame in both streams at every offset. Cross the number of fixed pairs (zero through four) with unchanged or changed report membership. Count persistent warnings and partition other cases in the same order as the earlier study, first loss of matched support, then a control warning, then loss of the shifted warning. For unshifted reports count only support loss and loss of the warning.

The primary comparison counts original new forward warnings that fail to persist **despite two or more fixed pairs and unchanged membership**. Also report persistence despite changing frames. Check if every change at unchanged membership requires a frame change. Describe the affected passages and report the fraction of all scheduled windows in the primary subset, pooled and averaged equally over passages, with a range omitting each passage. The different skies and histories do not add independent trajectories. Do not infer a field clock requirement or a probability of error.

Verify each recording's contributing frames against its membership masks. Reconcile all five nominal counts, both ends of each represented region, the ±25 ms partitions and unchanged membership against the published retiming summaries. Cross-check the forward subset by an independent direct enumeration. Publish only aggregate results.
