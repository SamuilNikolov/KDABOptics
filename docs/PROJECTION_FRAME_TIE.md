# How often were two exposures equally close?

**The simulated schedule produced 13,613 exact ties among 37,823 matched report times (36.0%).** Selecting the later exposure on these ties reduced the number of new warnings for a forward 25 m shift from 920 to 893. For a rearward shift it increased the count from 809 to 822. Both rules warned on every previously quiet window for the same displacement to the right.

[Plan](PROJECTION_FRAME_TIE_PLAN.md) · [Aggregate results](metrics/projection_frame_tie.csv) · [Time selection](../airwatch/projection_frame_tie.py) · [Replay](../airwatch/projection_frame_tie_study.py) · [Tests](../airwatch/test_projection_frame_tie.py)

## Why exact ties occur

The [primary comparison](REPORT_PROJECTION.md) requested an image at the estimated measurement time. The 1 Hz scheduled receipts fell on integer seconds. Age estimates were multiples of 25 ms and nominal exposure times were multiples of 1/30 s. For an age estimate of 450 ms, the request at the third receipt fell at 2.550 s, exactly between exposures at 76/30 s and 77/30 s. A tie requires both observations to be present on the selected track. This mechanism concerns the estimated age used to select images. Simulated measurement times also included continuous jitter.

We retained the original Guarded tracks, reports, lock, 50 ms tolerance and reporting losses. We chose the earlier exposure in the primary calculation and the later exposure in the sensitivity calculation. Of 63,360 scheduled slots, 37,823 matched an exposure before window screening. Among the ties, 13,557 spanned one frame interval, 22 spanned two and 34 spanned three. Exactly 4,121 of 11,102 usable controls included a tied pair. Every original comparison kept the same reports.

The frequency of exact ties depends on the discrete simulation clocks. These counts cannot predict the rate on an independently timestamped camera. The [field timing solver](ROOFTOP_INTERVAL.md) uses the measured exposure times.

## Warnings on the same images and reports

The table uses the original age correction and a fixed threshold of five. Each displaced row compares with its own unshifted control under the same tie convention.

| Report displacement | All warnings, earlier | All warnings, later | New, earlier | New, later |
|---|---:|---:|---:|---:|
| None | 756 | 752 | — | — |
| 25 m forward | 1,625 | 1,589 | 920 | 893 |
| 25 m behind | 1,512 | 1,529 | 809 | 822 |
| 25 m right | 11,102 | 11,102 | 10,346 | 10,350 |
| 25 m left | 11,074 | 11,074 | 10,346 | 10,350 |

Changing only the tie convention introduced five control warnings and removed nine. This change in the control set accounts for the four additional new rightward warnings.

To hold the controls fixed as well, we restricted the comparison to **10,341 windows quiet under both conventions**. The earlier rule gave 918 forward and 804 rearward warnings. The later rule gave 884 and 822. The difference between the two directions thus fell from 114 to 62 warnings. All 10,341 windows warned for each lateral direction under either convention.

The 52-window reduction represented 0.33 percentage points of the 15,840 scheduled windows. The difference decreased on eight passages and remained unchanged on one. With equal passage weights, the reduction was 0.36 points, ranging from 0.27 to 0.41 after omitting one passage at a time. With an additional 100 ms of unreported age, the forward count was already below the rearward count. On the 10,326 common quiet windows the difference changed from −279 to −344.

The [image interpolation comparison](PROJECTION_INTERPOLATE.md) estimates the anchor from observations bracketing the requested time. It preserves the original measurements on exact matches.

## A later exposure and a later request

In the [timing archive](PROJECTION_INTERVAL.md) a one-tick increase of 1/240 s moved every tied request toward the later exposure. It also took one previously matched request outside the 50 ms tolerance. Under the original correction the later-exposure convention gave 752 control warnings. Moving the request by one tick gave 751. The distinction matters at a timing boundary even when the total number of affected observations is small.

## Verification

~~~powershell
python -B -m unittest airwatch.test_projection_frame_tie
python -B -m airwatch.projection_frame_tie_study Results/projection-interval.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/projection-frame-tie.sqlite Results/projection_frame_tie.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The archive retains query times, exposure assignments, residual vectors, masks, decisions and provenance for each replay. Earlier and one-tick-later assignments and scores reproduced the preceding archive exactly. Independent enumeration checked 380,160 slot assignments. A separate calculation used the difference between measured anchors to reconstruct the later-exposure residuals. It verified 475,200 decision entries and 250 summary values.

In the public file the slot counts repeat across arms. The control event is a warning. A displaced event requires a new warning. The `common` columns restrict each comparison to windows eligible under both conventions. Only the control row contains the paired forward-minus-behind contrast. Its percentage-point change is later minus earlier, calculated on the full schedule.
