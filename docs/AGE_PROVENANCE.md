# When does a zero age mean fresh?

A position reported 42 m behind an aircraft moving at 70 m/s could be 600 ms old. The same pixels and coordinates could also represent a fresh 42 m discrepancy. The difference is what we can establish about **when that position was measured**.

We replayed 29 simulated two-camera recordings with 1 Hz reports. On the 23 earlier recordings, a stable, explicitly identified clock with ±50 ms measurement noise detected both signs of a 40 m shift on **3,230 of 3,517 eligible histories**. Counting all 5,888 scheduled histories lowers that result from **91.8% to 54.9%**. This assumes a measurement channel we do not have for the real landing. It also assumes the selected optical track is fixed before adding the shift.

The [assignment study](REPORT_ASSOCIATION.md) relaxes the fixed-track assumption on simultaneous two-camera captures and projected two-target cases.

## What the real archive gives us

The middle report in the [real landing comparison](FLIGHT_RESEARCH.md) also appears in an [archival snapshot](https://adsbexchange.com/data-products/sample-data/). Its snapshot epoch matches the trace epoch and its `seen_pos` is zero. The three trace rows lack a separate time tag identifying the underlying position measurement. The two files come from the same provider.

Current [ADS-B Exchange field definitions](https://www.adsbexchange.com/version-2-api/) and [readsb documentation](https://github.com/wiedehopf/readsb/blob/dev/README-json.md) describe `seen_pos` as time since the last position update relative to the snapshot. This does not establish when that position was physically measured aboard the aircraft. We have no independent confirmation of how the historical extract was generated.

A [local inventory](../airwatch/snapshot_timing.py) found 4,909 rows with numeric coordinates within latitude and longitude limits out of 5,554 records. Of these 4,909 rows, 3,954 had zero, none had a positive value up to 0.8 s, and 955 exceeded 0.8 s. That distribution describes **one snapshot**. It does not prove the zeros are resets. It also gives no basis for imposing an 800 ms maximum on the archive. We withheld the real timing correction. Treating an archive timestamp as a verified sensor epoch could create false confidence.

## Try three identical position histories

Run these offline examples from the project root. All use three early and three late positions with identical motion and a late residual of −42 m. No camera, model weights, external service or archive is needed.

```powershell
python -B -m airwatch.age_window docs/examples/clock_stale.json
python -B -m airwatch.age_window docs/examples/clock_fresh.json
python -B -m airwatch.age_window docs/examples/clock_invalid.json
```

| Late timestamp evidence | Timing-only range | Output |
|---|---:|---|
| Verified 600 ms age | −7 to +7 m | Inside the comparison band |
| Verified zero age | −49 to −35 m | Report behind camera |
| Invalid zero-filled tags | No range | Missing evidence |

The [window tool](../airwatch/age_window.py) is a retrospective diagnostic. Supply one already associated observation per sample in snapshot order. Set the start and snapshots on the same time scale. The tagged epoch must refer to the same position key. Use a separate calibration entry keyed by clock and generation, with jitter and common bias bounds in seconds. Change generation after a restart or a calibration discontinuity. Record delivery separately and join tags that were available by the chosen deadline. Repeated sample keys are rejected. Only explicit Boolean validity, position-epoch provenance and an exact match to a calibrated generation admit a tag. Neither an API update nor a local packet arrival qualifies. There is no authentication or independent validation of a producer's declarations in this experiment.

The tool requires at least three trusted usable observations in each window. It does not infer missing times. Set the maximum age only where independently justified. A conflict indicates incompatible timing bounds. An unresolved interval overlaps a decision boundary. An inside result means the timing-adjusted residual stayed within the comparison band under these assumptions. None of the states identifies a cause.

## Estimator and controls

The [estimator](../airwatch/age_provenance.py) keeps the [moving-target optical selection](ACQUISITION.md) fixed. Each recording contributes 256 simulated report histories using the same report opportunities, loss and noise as [the earlier timing study](TIMING_HINTS.md). Each sign reuses the control's images and receiver errors. There are five early reports around seconds 2–6 and five late reports around 10–14, before 15% simulated loss. Speeds must be at least 8 m/s. The injected displacement starts between the windows. The calibration window must be free of the displacement we are testing.

Both early and late positions can now be stale. Their simulated ages lie in 0–800 ms. Jitter draws vary independently in that interval. The measured age equals actual age plus a shared offset in ±300 ms and independent reading error, usually ±50 ms. Signed raw readings are retained because a clock bias can produce small negative differences. The model uses optical speed as a first-order correction, so acceleration, optical error and spatial noise remain in the residual.

For each observation divide reported minus optical station by optical speed. For each late and early pair, take the difference of these time residuals and add bounds on the difference between their ages. A common clock bias cancels only across matching calibrated generations. Intersect the resulting range with the one obtained by bounding the ages separately. Take the median over early samples, multiply by the late optical speed and take the median over late samples. The implementation conservatively propagates endpoints. It leaves the early clock fit unclipped to preserve cancellation. **These intervals model timing uncertainty only.** They do not cover every optical, identity or position error.

The [primary table](metrics/age_provenance.csv) compares five methods. Blind uses the assumed physical range for every age. Literal clips all numeric readings to that range and trusts them to ±50 ms regardless of source. Independent uses separate calibrated bounds. Shared also cancels common offsets. Required does the same but drops missing or invalid tags. Other methods use the full assumed range when a tag is absent. The strict example tool uses required mode.

### When the channel works

The 23 earlier replays yielded 3,517 eligible comparisons per sign for the first four methods. All rows below use those same comparisons. A control alert requires the entire interval at least 20 m from zero in one direction. The last column counts shifted arms incorrectly judged inside, out of 7,034 shifted arms. No eligible comparison failed the opening identity proxy in this run.

| Timing case and rule | Control alerts | Inside | Unresolved | +40 m hits | −40 m hits | Shifted inside |
|---|---:|---:|---:|---:|---:|---:|
| Jitter, blind | 1 | 0 | 3,516 | 395 | 326 | 0 |
| Jitter, independent | 1 | 522 | 2,994 | 1,420 | 1,193 | 0 |
| Jitter, shared | 4 | 3,230 | 283 | 3,399 | 3,348 | 4 |
| Fresh, shared | 12 | 3,113 | 392 | 3,299 | 3,331 | 12 |
| 30% late tags invalid, shared | 4 | 2,690 | 823 | 2,998 | 2,975 | 4 |
| 50% tags absent, shared | 1 | 943 | 2,573 | 1,626 | 1,572 | 0 |

In the jitter case, sharing the offset reduced mean interval width from 52.88 to 10.14 m. Only 2,136 of 3,517 intervals contained the exact injected value. The complete interval was within 10 m in 2,202 histories. A high signed detection rate does not guarantee an accurate displacement estimate. With half the tags missing, required mode had only 436 eligible histories.

### Shift size

The [displacement sweep](metrics/age_power.csv) varies the same late residual from ±10 through ±120 m. A success must trigger correctly for **both** directions on the same history. This is a stricter test than pooling the two signed rates. Rates inherit all original camera and clock assumptions. The first tested size above 90% is a grid statistic, not a minimum detectable displacement.

| Timing treatment | Six recent pairs, 1,336 eligible of 1,536 | Earlier pairs, 3,517 eligible of 5,888 |
|---|---:|---:|
| Jitter, independent bounds | 80 m | 80 m |
| Jitter, shared offset | 35 m | 40 m |
| 30% late invalid, shared | 50 m | 60 m |
| 50% missing, shared | 80 m | 80 m |

At 40 m, exactly twice the alert threshold, passing both directions is algebraically equivalent to keeping the original interval inside ±20 m, apart from endpoint ties and the association check. At 30 m the analogous tolerance is ±10 m. These counts reuse the same residuals and cannot independently validate a threshold. The sweep tests an existing assigned track. It cannot determine when a large discrepancy would break the assignment.

## When the channel fails

With a true change from zero to 700 ms of age, resetting the numeric field to zero produced **3,000 false control alerts** with literal timing. Marking the field invalid cut this to 17 under the shared rule, with 3,500 unresolved and no resolved inside controls. Required mode withheld every comparison. Incorrectly marking those same zeros valid produced 2,673 false alerts and 1,802 shifted arms judged inside.

A second failure uses constant 400 ms age and a clock offset changing from −200 to +200 ms. An explicit new generation produced no control alerts and 3,507 unresolved controls. Omitting the generation change produced 670 alerts. Clock continuity must be established outside the estimator.

### Can a second timing channel catch those failures?

The [second-channel experiment](metrics/clock_crosscheck.csv) simulates another position-epoch source on exactly matched delivered reports. The [check](../airwatch/clock_crosscheck.py) compares how the difference between the two clocks changes across windows. Each clock must stay in one generation for that pair. If any change exceeds the sum of all four jitter tolerances, discard the decision as a conflict. The check does not choose a correct clock or compensate a position. Comparing nominally separate feeds sharing the same upstream error can fail completely.

| Falsely valid zero, earlier replays | Histories tested | Vetoed | False alerts remaining if untested histories proceed |
|---|---:|---:|---:|
| Second channel on 20% of reports | 1,414 | 1,414 | 1,618 |
| Second channel on 50% | 3,227 | 3,227 | 231 |
| Complete independent channel | 3,517 | 3,517 | 0 |
| Complete copy with common source error | 3,517 | 0 | 2,673 |

Requiring a successful comparison on a healthy jitter stream with 50% secondary availability left 3,227 eligible, with 4 control alerts and 3,116 and 3,071 signed hits. A restart only in the secondary source vetoed every otherwise healthy history in the full-coverage stress. Clock disagreement is grounds to withhold a conclusion. It does not identify which device failed.

## Reproduction

The [snapshot inventory](../airwatch/snapshot_timing.py) accepts a local JSON or gzip snapshot and prints counts only. The public checker uses the stored tables. Full regeneration requires the same 29 extracted optical pairs used for the earlier timing experiment. Keep raw records and camera files private.

```powershell
python -B airwatch/check_age_provenance.py
python -B -m unittest airwatch.test_age_provenance airwatch.test_timing_hints
$pairs = Get-ChildItem Results/PixelPair/pair -Directory -Filter '*_1' |
  Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.age_provenance_trials Results/age.csv @pairs
python -B -m airwatch.clock_crosscheck_trials Results/cross.csv @pairs
python -B -m airwatch.age_power Results/power.csv @pairs
```

The schedules reuse noise across methods and some histories across scenes. None of these counts represents independent flights. No correction has been enabled by default in the tower.
