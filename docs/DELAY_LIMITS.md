# Can a receiver bound on hidden delay recover a missed direction?

**A valid 500 ms upper bound helped detect backward displacement. It left the forward result unchanged.** With 500 ms actual hidden age and a sparse independent timestamp, the bound recovered 798 additional −25 m ramps. It also caused 19 more false directions on a −15 m plateau. This is a sensitivity test. The receiver has no measured guarantee of that age bound in real traffic.

[Paired counts](metrics/limits.csv) · [Clock rules](../airwatch/delay_limits.py) · [Replay](../airwatch/limit_study.py) · [Original ramps](STEREO_DRIFT.md)

## Where the asymmetry comes from

Let `p` be the primary age estimate in seconds and `C` the largest extra delay permitted by an external assumption. Allow `[p − 0.05, p + C + 0.05]`. When a second source timestamp is available, give it ±50 ms and intersect the two ranges. Only then expand the result by ±20 ms for camera time error. These bounds describe clock uncertainty alone.

The comparison adds optical speed times the estimated age to the report-minus-camera difference after allowing for exposure time. Positive speed along the runway is required. Increasing the upper age bound can raise the upper displacement endpoint and prevent a behind call. The lower endpoint stays fixed for the primary-only comparison. A forward displacement can be hidden by the delay throughout this sweep.

Apply the assumption at **all** 13 packet opportunities. Replay a hidden delay starting on the seventh. The displacement either steps immediately, or rises by 10 m per opportunity until it reaches the specified magnitude. The two-of-three decision needs a current vote. A direction requires the entire estimated interval to reach at least 20 m. Each cell reuses five simulated KDAB passages across three skies and 256 matched histories, including losses. The numbers below count histories out of 3,840.

| With actual 500 ms delay | False at zero | Silent at zero | +25 m ramp | −25 m ramp | False at −15 m |
|---|---:|---:|---:|---:|---:|
| Primary, ignore delay | 926 | 1,149 | 0 | 3,298 | 3,294 |
| Primary, 250 ms limit exceeded | 21 | 1,983 | 0 | 3,254 | 2,375 |
| Primary, 500 ms limit | 0 | 2,123 | 0 | 2,300 | 29 |
| Primary, 1 s limit | 0 | 3,051 | 0 | 0 | 0 |
| Independent when present, otherwise 1 s | 0 | 770 | 1,855 | 1,589 | 29 |
| Intersect with 500 ms limit | 0 | 670 | 1,855 | 2,387 | 48 |
| Intersect with 850 ms limit | 0 | 710 | 1,855 | 1,595 | 29 |

The independent time is missing on 40% of scheduled opportunities in expectation. All 1,589 previous −25 m hits were retained at the tighter 500 ms limit. Histories confirming that direction with no early or incorrect response rose from 1,507 to 2,248. The opposite ramp had the same 1,855 hits but histories passing that stricter check fell from 1,732 to 1,561. Mean clock interval width fell from 22.63 to 13.84 m while midpoint error rose from 3.93 to 6.12 m. The actual delay sits exactly at the center of the original 0–1 s reserve.

## When a time assumption fails

We deliberately challenge overly narrow limits. The strict rule discards a packet when the source intervals do not overlap. The release rule revokes the cap from the first conflict on a received packet, even if the image fit failed. It then uses the independent age whenever supplied and the 0–1 s reserve otherwise. The confirmation resets on revocation. Earlier decisions stand. A lost packet cannot trigger that change.

* With a zero cap and 500 ms actual hidden age the sparse independent times conflicted in all 3,840 histories. Discarding the conflicting packets left **209** histories with a false direction at zero displacement. Releasing the cap reduced that to **72**. All 72 had already fired before the first conflict. Starting with the full reserve gave zero here.
* With both clocks reporting the same stale epoch there were **zero clock conflicts**. Under a zero cap, 1,010 histories gave a false direction at zero displacement. Even using the full reserve on missing tags left 611 false directions. Agreement cannot prove clock independence.
* For the 850 ms actual delay, releasing an invalid 250 ms cap still yielded 208 false directions in the sparse independent control. A violation discovered later cannot make earlier conclusions reliable.

There is no policy change in the live tower. Hidden age, missing tag probability and spatial noise are experimental inputs. A discrepancy cannot establish its cause. Measured times, calibration and real reference positions remain necessary.

## Reproduce and audit

```powershell
python -B -m airwatch.limit_study Results/rolling.sqlite Results/confirm.sqlite Results/drift.sqlite Results/limits.sqlite Results/limits.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_delay_limits
```

The version 1 archive verifies the original primary and sparse clock baselines against KD-465 on all ramp and zero controls, and KD-463 on the 500 ms steps. The clock test spans 0, 250, 500 and 850 ms actual delay. Six candidate limits and the open policy give 128 timing treatments. There are 13 shift schedules each. The original independent loss mask is used throughout.

* Join `results` to `bounds` on arm and take id. `interval` is a zlib-compressed little-endian float64 array shaped 256 × 13 × 2 with unshifted metre bounds. Add the test's `delta_m` vector before voting. NaNs mean missing outcomes. Recover conflict and reset flags with NumPy unpackbits in big bit order reshaped to 256 × 13. For other missing causes join the original packets on id, draw and j.
* Decode packet and confirmed arrays with `airwatch.drift_study.unpack`. Use the [ramp outcome definitions](STEREO_DRIFT.md#experiment-and-analysis). Exclude rows with zero `inside_slots` from all pre-crossing rates. An immediate crossing leaves no opportunity to confirm inside, so all histories mechanically count as `inside_silent`. Conflict counts include received reports even when optical evidence is missing. `range` and `open` do no conflict check. `open` uses the independent tag directly and a full reserve if absent.
* `usable` and `contains_shift` count post-change interval estimates and how often they contain the imposed displacement, before the coverage gate. The mean width and absolute midpoint errors in metres use only available intervals. `unavailable` and `ambiguous` count packet votes after the gate. These interval metrics repeat across each treatment's shifts because adding a constant per report translates both the estimate and truth equally. Use matched draws and group by passage. These are development replays.
