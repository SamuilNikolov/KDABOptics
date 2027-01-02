# Checking a 25 m shift in the rooftop replay

The [constructed example](examples/synthetic_rooftop_projection.json) starts with a fixed camera, one reported position and a horizontal direction for each eligible observation. The [calculation](../airwatch/rooftop_projection.py) projects the original and two copies moved 25 m forward and 25 m to the right, respectively. It checks the six declared scores for the original and forward copy, then scores the rightward copy on the same frozen track. The example contains no field measurements.

~~~text
python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_projection.json
python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_projection.json --landmarks docs/examples/synthetic_rooftop_landmarks.json
python -B -S -m unittest airwatch.test_rooftop_projection airwatch.test_rooftop_score airwatch.test_rooftop_landmarks airwatch.test_rooftop_direction
~~~

The same commands now include the [first warning and fitted sign](ROOFTOP_FIRST_SIGN.md#run-the-constructed-rehearsal) for each displaced stream. Count one first warning per entry, separately from the three window outcomes. Missing coverage remains in the scheduled denominator.

## What stays fixed

Use the [version 2 manifest](ROOFTOP_EPOCH.md) and [timestamp register](ROOFTOP_SOURCES.md). The **outcomes** file uses version 4. Freeze optical entry, frame indices and image measurements independently of all report coordinates. Preserve the [selection and timing rules](ROOFTOP_TRACK.md) and the [score definition](ROOFTOP_SCORE.md). Do not use the report positions to choose the camera calibration, track, correspondence or observation time.

* **cameras** gives one camera per recording, shared by every entry. Use null if the manifest has no geometry. Record the optical center **center_enu_m** and report positions in the same east, north and up frame in metres, with a common height datum. **axes_enu** contains the right, down and forward unit vectors of the camera as rows. The rotation must preserve handedness. Its row dot products must agree with the identity to within $10^{-8}$.
* Use one rectified, fully active rectangular image with square pixels. **width** and **height** count pixels. **principal_px** and the frozen **anchors_px** use the center of the upper left pixel as $(0,0)$. The focal length comes from the manifest. Crop out invalid borders and update the principal point before freezing the calibration. The rectangular check does not account for occlusion, lens distortion, stabilization or invalid regions inside a crop.
* **positions** replaces both lists of projected points. Supply one item for each of the 12 slots in receipt order. Use null only when no frame qualifies under the track and timing checks. Otherwise preserve the selected update **key**, its **enu_m** position and the horizontal ground track **course_en** as east and north components. The squared length of that direction must be within $10^{-8}$ of one. If the course is unavailable, use null and keep the original position. If the position cannot be used, set both vectors to null and keep the key.

## Checking the fixed pose

The second command includes a separate [survey record](examples/synthetic_rooftop_landmarks.json). The [check](../airwatch/rooftop_landmarks.py) applies the aircraft camera to each withheld landmark before any aircraft comparison. Without the survey file the output **landmark_check** is null. Use the full command for a pilot.

Enter the surveyed locations of all fit landmarks in **fit_enu_m**. For each withheld landmark in **held**, supply one surveyed position **enu_m** and the two independent image measurements **before_px** and **after_px**. Keep the same keys and center or edge assignments in the [manifest](ROOFTOP_MANIFEST.md) throughout. The fit and check sets must be disjoint in both labels and coordinates. Use null for an unseen observation. Preserve measurements even if an incorrect camera projects the point outside the frame.

In the constructed example the center projects to (960, 540). The first measurement is (959, 541), so the signed residual is (1, −1). The edge projects to (1840, 460). The four residual lengths are $\sqrt{2}$, $\sqrt{8}$, $\sqrt{5}$ and $\sqrt{13}$ pixels in the order center then edge, before then after. All four are below the proposed limit of $f/1000=8$ pixels.

The checker verifies projected minus measured coordinates to $10^{-8}$ pixel per component. It also checks the budget decision directly from the squared length before rounding. Equality qualifies. An inconsistency rejects the input. A consistent residual above the limit, an unmeasured point or an outside projection disqualifies the recording from precision comparison. Keep the three scheduled windows per optical entry and leave all position slots empty for that recording.

The output counts recordings once, regardless of aircraft count. Each withheld point contributes two checks. Outside projections take precedence over missing measurements. The **over_budget** count is a subset of **checked**. These [tests](../airwatch/test_rooftop_landmarks.py) cannot establish survey accuracy or verify that the pose was estimated without the withheld points. Preserve the [fit records](PHONE_PILOT.md#fit-the-pointing-direction-and-check-independent-landmarks) for independent review.

## From metres to pixels

For position $\mathbf p$ and horizontal course $(t_E,t_N)$, the forward copy is $\mathbf p+25(t_E,t_N,0)^\mathsf T$. The rightward copy is $\mathbf p+25(t_N,-t_E,0)^\mathsf T$. For a northbound aircraft the second shift is eastward. For an eastbound aircraft it is southward. Each point goes through Eqs. (1) and (2) of the [paper](../paper/manuscript.pdf) separately. A change in depth affects both image coordinates. A displacement along the line of sight can leave the projection unchanged.

Keep a point only for positive depth and $-0.5 \le u < W-0.5$, $-0.5 \le v < H-0.5$. Check each copy even if the original falls outside the frame. The calculation uses fractions formed from the decimal representations of the parsed numbers through projection, scoring and comparison with the squared threshold. This preserves arithmetic at the boundary. Survey and measurement uncertainties remain.

## Worked example

The camera faces north. The first report is 325 m east, 5,000 m north and 25 m above the camera. Its image coordinates are (1480, 500) pixels. With an eastward track and an 8,000 pixel focal length the copy moves $8000(25)/5000=40$ pixels to the right. The first three anchors coincide with the original projections. The next two coincide with the shifted projections. These anchors were constructed to exercise both directions of the decision.

| Window | Original pairs | Shifted pairs | Original score | Shifted score | Comparison |
|---|---:|---:|---:|---:|---|
| First | 3 | 3 | 0 | 5 | Gain |
| Second | 2 | 2 | 5 | 0 | Loss |
| Third | 4 | 2 | 0 | 5 | Different reports |

The last two shifted points project to horizontal coordinates 1920 and 1950. Both fall outside the 1920 pixel image. One more window warns after displacement, but the only net increase comes from the window with different reports. On matched reports the gain and loss cancel.

The output separates **missing_position**, **missing_course**, **control_outside** and **forward_outside**. The first two are mutually exclusive. Outside counts include nonpositive depth and can overlap across conditions. The [tests](../airwatch/test_rooftop_projection.py) also cover a point entering the image, an oblique course and a radial course.

This rehearsal tests the nominal projection given the recorded inputs. It cannot verify the origin of the coordinates, calibration accuracy, independence of the link or validity of a course estimate. Review those records privately under the [pilot protocol](ROOFTOP_VALIDATION.md). Check [timing sensitivity](ROOFTOP_INTERVAL.md) separately. Keep recording labels, survey data, trajectories and individual outcomes out of public releases.

## Comparing directions

The [direction comparison](../airwatch/rooftop_direction.py) uses the same version 4 file. The condition field **forward_25m** identifies the supplied pair of results. No second track, second course, rightward score or separate report position is accepted. The program computes the additional score directly. Missing course withholds both shifts. The input labels, selections, receipt order and control score are unchanged.

The example follows an eastbound aircraft. Moving the report to its right shortens the depth from 5,000 to 4,975 m. All nine projections remain in view and no rightward score reaches five. The example illustrates how the available observations can differ between directions.

| Window | Original | Forward | Right | Same reports in all three | Common quiet outcome |
|---|---|---|---|---|---|
| First | Quiet | Warn | Quiet | Yes | Forward alone |
| Second | Warn | Quiet | Quiet | Yes | Control warned |
| Third | Quiet | Warn | Quiet | No | Changed membership |

Under **direction**, **by_direction** compares each shift with the original on its own matched reports. There is one matched quiet window forward and two rightward. The third window qualifies only for the rightward comparison. **gain_outside_common** records any gains that would disappear when both directions must use the same reports.

For the joint comparison, require at least two reports and exactly the same slots in all three conditions. Split **common_matched** into **common_warned** and **common_quiet** using the original score. Among quiet originals, count gains in both directions, neither, forward alone and right alone. Subtract the forward-alone count from the right-alone count. Divide this difference by the number of scheduled windows, then separately by the number of common quiet windows. The latter is undefined when there are none. Also average scheduled rates within flights and within sessions before giving each group equal weight.

In this example one forward-only gain gives a right-minus-forward difference of −33.33 percentage points over three scheduled windows and −100 points over a single common quiet window. These values exercise the calculation only. The [tests](../airwatch/test_rooftop_direction.py) cover all 4,096 combinations of three four-slot masks and all eight decision patterns when membership agrees.
