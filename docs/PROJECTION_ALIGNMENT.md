# How sensitive are the warnings to image alignment?

**Of 920 new warnings for a 25 m forward change, 826 persisted for every allowed exposure choice. With an additional image translation of up to one scaled unit, 172 persisted.** For the same distance rightward, 9,692 of 10,346 persisted under both perturbations. These results concern individual decisions on the original simulated recordings. They do not predict how many warnings a particular camera misalignment will cause or remove.

[Analysis plan](PROJECTION_ALIGNMENT_PLAN.md) · [80 aggregate rows](metrics/projection_alignment.csv) · [Calculation](../airwatch/projection_alignment.py) · [Replay](../airwatch/projection_alignment_study.py) · [Figure](../airwatch/projection_alignment_figure.py) · [Tests](../airwatch/test_projection_alignment.py)

## What was held fixed

We used the [measured optical anchors](REPORT_PROJECTION.md), their original track assignments, and the same simulated 1 Hz reports. We repeated the [exposure analysis](PROJECTION_JITTER.md) with up to 25 ms of uncertainty per report. After forming each comparison, we translated the mean image residual by a vector common to the unshifted and displaced conditions. Translation did not change which reports or exposures qualified.

One scaled unit is the focal length in pixels divided by 1,000, or 8.13 to 14.66 pixels for these lenses. The [rooftop protocol](ROOFTOP_VALIDATION.md) proposes this allowance as a check on withheld landmarks. It is an experimental sensitivity parameter. A landmark check cannot guarantee this accuracy at the aircraft, and a uniform image shift cannot represent every calibration error.

## Guarded with the shared age correction

The original replay scheduled 15,840 windows per condition. In 11,102 there was sufficient evidence at the nominal time. In 11,092 the control and shifted conditions retained matched support for every time choice. A new warning requires a quiet matched control. Unshifted counts below are warnings on reports with no injected displacement.

| Maximum translation, scaled units | Unshifted | 25 m ahead | 25 m behind | 25 m right | 25 m left |
|---|---:|---:|---:|---:|---:|
| Original, fixed time | 756 | 920 | 809 | 10,346 | 10,346 |
| 0, varying time | 733 | 826 | 738 | 10,319 | 10,319 |
| 0.25, varying time | 643 | 592 | 520 | 10,205 | 10,205 |
| 0.50, varying time | 565 | 417 | 361 | 10,081 | 10,083 |
| 1.00, varying time | 445 | 172 | 130 | 9,692 | 9,722 |
| 1.00, fixed time | 452 | 208 | 147 | 9,737 | 9,767 |

The 172 forward events represent 18.7% of the original 920 and 1.09% of all scheduled windows. They came from five of nine passages. Giving the passages equal weight yielded 1.33% of scheduled windows. Omitting one passage at a time gave 0.94–1.49%. The 445 persistent unshifted warnings show why persistence alone cannot identify a fault.

Of the 654 forward events that persisted under timing alone but lost that guarantee at one unit, 337 could lose the displaced warning alone. In 183 the control could warn while the displaced warning persisted. Another 134 failed both margin checks, potentially for different translations. For 25 m right, 597 of the 627 losses arose solely from the quiet-control requirement.

The [common-offset analysis](PROJECTION_DIRECTION.md) fixes exposure timing and uses one offset of length one throughout each recording. At least 420 of the 920 original forward events remained under any such combination of directions, although only 208 persisted individually for every direction.

## Exact margin calculation

For a fixed choice of frames let $x$ and $y$ denote the two scaled mean residual vectors for the control and the shifted report. For a common translation $u$ with $\lVert u\rVert\le B$, a new warning requires

$$
\lVert x+u\rVert < 5, \qquad \lVert y+u\rVert \ge 5.
$$

Both conditions hold for every translation in the disk exactly when the control norm is strictly below $5-B$ and the shifted norm is at least $5+B$. To see this, orient the translation along the control vector to maximize its norm, or opposite to the shifted vector to minimize that norm. The two directions need not agree. For an unshifted warning by itself only the lower limit applies.

For all timing choices, use the largest control norm and smallest shifted norm and require matched support throughout. Testing all translations for each window produces an intersection of decisions. Losing this guarantee means at least one allowed choice changes the outcome. The choices that change different windows need not coincide. The analysis gives neither a probability nor the minimum count under a shared camera offset.

## Verification and reproduction

An independent calculation enumerated 1,340,438 distinct exposure selections across both trackers and both ages. It reconstructed the projections directly, checked all five conditions, verified the slots attaining both extrema and reproduced every aggregate count and rate. The largest disagreement in the finite extrema was below 0.000001 scaled unit. The tests cover equality at the inclusive warning threshold, changed packet masks, a missing comparison, loss categories and agreement with the timing study at zero translation.

The first command checks the public data. The second generates a supplementary figure from the aggregate CSV. The last requires the original private archives and fresh paths. Store private output under Results.

```powershell
python -B -m unittest airwatch.test_projection_alignment
python -B -m airwatch.projection_alignment_figure Results/alignment.pdf
python -B -m airwatch.projection_alignment_study Results/jitter.sqlite Results/retiming.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/alignment.sqlite Results/projection_alignment.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The local archive retains the original recording links. For each profile and timing setting the arrays have dimensions treatment, history and window. The two slot arrays have a final report dimension. A slot of −1 means no observation and −2 means that no matched selection attained a finite extremum. The parent archives supply the detailed timing options, simulated draws and image tracks.
