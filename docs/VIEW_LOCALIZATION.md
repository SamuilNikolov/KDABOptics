# Locating the aircraft in the two views

**The oblique view retained an advantage on the ten analytical paths even when the image point could move by one scaled unit.** Consider a report displaced 25 m forward and an error of at most one unit (about 4.414 pixels) in the projected aircraft point. With the nominal timing correction, at least 1,664 windows newly warned in the oblique view and at most 486 near the flight axis. The difference was therefore at least 1,178 of 2,880 scheduled windows, or 40.90 percentage points. An additional 100 ms of unobserved report age reduced that lower limit to 831 windows (28.85 points).

This is a sensitivity calculation for the [analytical comparison](VIEW_GEOMETRY.md). We have no measured bound on image error for these trajectories. The [pending recordings](VIEW_PANEL_STATUS.md) would also test acquisition, association and track continuity, all fixed here. The nine simulated passages used for detector development are a different sample.

[Exploratory plan and derivation](VIEW_LOCALIZATION_PLAN.md) · [Aggregate counts](metrics/view_localization.csv) · [Original paired comparisons](metrics/view_geometry_contrast.csv)

## How to read the limits

Each of the ten paths contributes 96 simulated 1 Hz report histories, each with three windows of four scheduled receipts. Both views use the same reports. In either timing condition, the same 37 windows lack the two required receipts and contribute no warning. The denominator remains 2,880. No choice of image position changes this support.

A **new warning** requires a quiet comparison before displacement and a warning after displacement on the same reports. The two comparisons use the same image measurement. If the measured point moves, both mean residuals change by the same vector. For example, if the two residuals coincide, moving that point cannot produce a new warning. Allowing a different image point in each comparison would sometimes count one.

The radius $B$ bounds the length of that vector after multiplication by $1000/f$, where $f$ is the focal length in pixels. With the specified 1,280 pixel width and 16.5° horizontal field, one unit is about 4.414 pixels. The threshold is five units, with equality counted as a warning. A bound on each contributing image error implies the same bound on their mean. The one-unit radius is a sensitivity setting. A [landmark check](ROOFTOP_VALIDATION.md) at this tolerance would not establish it for a moving aircraft.

* **Control** and **new** give the counts guaranteed and possible for unshifted warnings and new warnings, respectively. The two endpoints need not occur for the same errors.
* **Excess** counts the extra possible new warnings if the two comparisons could use different image points.
* **Low** and **high** bound the difference in new warnings, oblique minus near, in percentage points of all scheduled windows. Low subtracts the near upper count from the oblique lower count. High subtracts the near lower count from the oblique upper count.
* **Paths** counts the paths with a strictly positive lower limit out of ten.

## Nominal report age

The 500 ms correction retains the original ±50 ms jitter, position noise and losses.

| B | Near control | Near new | Excess | Oblique control | Oblique new | Excess | Low | High | Paths |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.00 | 82–82 | 163–163 | 0 | 88–88 | 2,214–2,214 | 0 | 71.22 | 71.22 | 10 |
| 0.25 | 64–117 | 119–232 | 0 | 63–114 | 2,073–2,361 | 0 | 63.92 | 77.85 | 10 |
| 0.50 | 50–146 | 65–306 | 10 | 51–148 | 1,932–2,471 | 0 | 56.46 | 83.54 | 10 |
| 1.00 | 31–234 | 16–486 | 11 | 27–239 | 1,664–2,653 | 0 | 40.90 | 91.56 | 10 |
| 1.50 | 17–341 | 0–694 | 19 | 15–347 | 1,412–2,771 | 0 | 24.93 | 96.22 | 10 |
| 2.00 | 10–518 | 0–981 | 24 | 8–519 | 1,141–2,817 | 0 | 5.56 | 97.81 | 4 |
| 2.50 | 4–772 | 0–1,303 | 32 | 5–772 | 860–2,835 | 0 | −15.38 | 98.44 | 0 |
| 3.00 | 3–1,104 | 0–1,673 | 34 | 3–1,121 | 579–2,840 | 0 | −37.99 | 98.61 | 0 |

At one unit, withholding one path at a time gave lower limits of **37.38 to 43.75** percentage points. Withholding both paths for one aircraft type gave **34.29 to 46.88** points. Every path retained a positive lower limit. At two units the aggregate limit was still positive, but only four paths individually retained that guarantee.

## An additional 100 ms of hidden age

The report represents an earlier position. The camera comparison still corrects for 500 ms.

| B | Near control | Near new | Excess | Oblique control | Oblique new | Excess | Low | High | Paths |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.00 | 89–89 | 129–129 | 0 | 133–133 | 1,622–1,622 | 0 | 51.84 | 51.84 | 10 |
| 0.25 | 63–121 | 80–185 | 3 | 104–187 | 1,511–1,716 | 0 | 46.04 | 56.81 | 10 |
| 0.50 | 53–148 | 51–236 | 11 | 75–223 | 1,432–1,827 | 0 | 41.53 | 61.67 | 10 |
| 1.00 | 27–235 | 9–390 | 16 | 42–353 | 1,221–2,060 | 0 | 28.85 | 71.22 | 7 |
| 1.50 | 19–348 | 0–588 | 26 | 27–552 | 986–2,330 | 1 | 13.82 | 80.90 | 6 |
| 2.00 | 10–530 | 0–821 | 38 | 13–821 | 775–2,567 | 0 | −1.60 | 89.13 | 3 |
| 2.50 | 4–800 | 0–1,155 | 42 | 5–1,153 | 564–2,734 | 0 | −20.52 | 94.93 | 0 |
| 3.00 | 4–1,120 | 0–1,500 | 56 | 5–1,654 | 326–2,810 | 0 | −40.76 | 97.57 | 0 |

At one unit the lower limit ranged from **25.42 to 32.06** percentage points on omitting one path and **21.40 to 36.07** on omitting one type. It was strictly positive on seven paths. For paths 5, 9 and 10 the lower counts at the oblique site equaled the upper counts near the axis at 1, 0 and 2, respectively. Thus the aggregate result allows ties on particular paths.

At two units the lower limit fell to −1.60 points. The bounds no longer establish which view produces more new warnings. This does not demonstrate a reversal. The upper bound on the unshifted oblique count was 821, compared with 133 warnings with exact image points. The difference in new warnings alone cannot set a tolerable unshifted warning rate.

## Scope and verification

The extrema are exact for each window given the numerical projections. We allow a different error in each window and view. Histories reuse exposures, so the sums are outer bounds. A single set of image errors need not attain all extrema together. These are deterministic limits for the specified paths and report draws. They do not quantify uncertainty across future flights.

The [aggregate check](../airwatch/view_localization_summary.py) reproduces the tables, control totals and omissions using the Python standard library. The [numerical replay](../airwatch/view_localization_study.py) needs NumPy and regenerates all 320 rows from public motion and report parameters. It reconciles the original paired counts at zero radius and checks inclusion across radii. An [independent angular calculation](../airwatch/test_view_localization_study.py) verified all 90,976 supported combinations of window, view, timing and radius. Neither run needs imagery or individual flight records.

    python -B -S -m airwatch.view_localization_summary
    python -B -S -m unittest airwatch.test_view_localization airwatch.test_view_localization_summary
    python -B -m airwatch.view_localization_study
    python -B -m unittest airwatch.test_view_localization_study airwatch.test_view_geometry
