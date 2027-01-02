# Why subtracting two warning totals can give the wrong paired change

For a 100 m rightward shift, the number of warnings rose from **756 to 7,894** in the fixed-threshold simulation. The difference of **7,138** includes **1,165** from windows that could no longer be compared on the same reports. On the 6,287 windows that retained identical reports, the shift introduced 5,973 warnings and cleared none.

[Report membership](metrics/projection_support.csv) · [Paired threshold counts](metrics/projection_thresholds.csv) · [Calculation](../airwatch/projection_balance.py) · [Tests](../airwatch/test_projection_balance.py)

## Accounting for a change

Each condition has 15,840 scheduled windows. A pair of decisions is matched if both windows are usable and include identical reports. A gain $G$ is a warning in the displaced stream on a quiet matched control. A loss $L$ is the reverse. Write $W_0$ and $W_d$ for all warnings before and after the shift. Let $U_0$ and $U_d$ count warnings in the respective streams outside the matched set. The matched warnings common to both streams cancel, leaving

$$
W_d-W_0=(G-L)+(U_d-U_0).
$$

The unmatched terms include a warning in one stream when the other has no decision, and warnings in windows with different contributing reports. A missing comparison never supplies a quiet decision. The raw difference is appropriate for a question about the total number of warnings. A direct comparison at fixed membership uses the matched term.

## Guarded tracking with estimated report age

| Shift | Matched windows | Gains | Losses | Unmatched original | Unmatched displaced | Matched change | Raw change |
|---|---:|---:|---:|---:|---:|---:|---:|
| 25 m forward | 11,102 | 920 | 51 | 0 | 0 | 869 | 869 |
| 25 m right | 11,102 | 10,346 | 0 | 0 | 0 | 10,346 | 10,346 |
| 60 m left | 9,886 | 9,259 | 4 | 129 | 564 | 9,255 | 9,690 |
| 60 m right | 10,032 | 9,438 | 0 | 162 | 710 | 9,438 | 9,986 |
| 100 m left | 5,244 | 5,004 | 0 | 516 | 1,181 | 5,004 | 5,669 |
| 100 m right | 6,287 | 5,973 | 0 | 442 | 1,607 | 5,973 | 7,138 |

The [availability audit](PROJECTION_SUPPORT.md) shows where the unmatched counts came from. For 100 m rightward, 3,208 previously usable windows lost the comparison, including 360 original warnings. Another 1,607 remained usable on different reports. They contained 82 original warnings and 1,607 displaced warnings. Thus $U_0=360+82=442$ and $U_d=1{,}607$. All 7,894 usable displaced windows warned. The 314 warnings that persisted on identical reports contribute to both totals.

Across two trackers, four timing rules and 32 displacements, the raw and matched changes differed in 32 of 256 comparisons. All 32 involved lateral shifts of 60 or 100 m. The remainder can have either sign. For example, with Silhouette tracking and receipt time, a 100 m leftward shift gave a raw increase of 3,581 and a matched increase of 4,591. The comparisons reuse the same images and trajectories. These counts do not estimate how frequently membership would change in a field recording.

## Verification

The public calculation joins the two existing tables by tracker, timing rule, direction and signed displacement. For each of the 264 conditions including controls, it recovers original warnings on changed reports by subtracting persistent warnings, matched losses and original warnings on lost comparisons from the original total. It checks the resulting counts against membership limits. It uses no private data.

~~~text
python -B -S -m airwatch.projection_balance
python -B -S -m unittest airwatch.test_projection_balance airwatch.test_rooftop_paired
~~~

The [private verification](../airwatch/projection_balance_study.py) independently evaluates the two residual components and the four report slots in each scheduled window. It checked the aggregate counts across 4,181,760 window evaluations, including the repeated controls. It requires the original simulation archive and NumPy.

~~~text
python -B -m airwatch.projection_balance_study Results/report-projection-v1.sqlite
~~~

The [rooftop rehearsal](ROOFTOP_PAIRED.md) uses the same accounting on constructed scores. No field estimates enter the table above.
