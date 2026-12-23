# Preserve evidence on a previously linked track

Under fast 3 m errors a 50 m lateral shift triggered all 288 image replays, yet [90 first responses](BLOCK_CONTRAST.md) lacked verified attribution. A shifted report can become geometrically closer to a different visible object. The live association policy abstains when a competitor appears. Discarding all optical history at that moment may also hide an abrupt change on the original track.

Consider a **separate historical comparison**. It keeps comparing a previously linked optical track to its earlier report ID when the same lock survives but a competing observation now fits the report. It cannot create a lock, replace a track, identify a new aircraft, or certify which aircraft owns the report. Retain the existing unambiguous acquisition rules. A competing match never refreshes the unique anchor. Reset at a missing measurement, track change, replacement of the lock object, camera movement or time gap. Do not interpolate. The ordinary association and its outputs remain unchanged.

Before using the simulated identity labels, record the first Robust 4.5 response. Show the age of the latest unique anchor on the current segment, the number of unique packets, and the time since competition began. For a conservative diagnostic require three unique packets including one in the last two seconds, and a complete 18-packet refit. For a broader comparison use one anchor without a timeout and retain the first estimate when no refit is possible. Keep the comparison provisional whenever there has been competition or the current report relies on historical support. A clean synthetic audit can confirm an experiment's correspondence but it cannot upgrade a provisional live identity.

Re-use three Block891 profiles (nominal, fast 3 m and a doubling at onset) with all 24 clips, 12 draws and 11 conditions. Verify the earlier first-response counts. Keep matched unchanged controls and all early indications. Measure against the earliest report at which the evidence was available. Compare the original estimate, the historical comparison at that same policy threshold, and its correlated optical refit using the report split. Do not select the best time or method per example. Count all absent, unknown or wrong attributions, and later check the retained optical track against the synthetic labels over the full segment.

Report the effects of separating evidence and identity, including all cases where the provisional comparison is wrong. This is a replay of single-report input with potentially multiple optical candidates. It cannot determine whether a feed is intentionally misleading or whether the measurement problem lies in the camera.

## Reproduction

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_historical_pair airwatch.test_historical_report
python -m airwatch.historical_trials "$r/Cadence836" "$r/Block891" "$r/Historical900" --until $until
python -m airwatch.historical_report "$r" --publish "$r/Historical900Tables"
python -m airwatch.check_historical
```

The raw decision is common to all three variants. The initial estimate requires a unique anchor in the current segment. The Linked row requires that anchor and the optical refit. Recent also requires three anchors, including one at most two seconds old. A refit is never substituted on a later packet. `competed` counts first responses with any competing report association in their current comparison segment. `competing` counts the subset with competition on that packet. `restored` counts checked correspondences where the earlier response had unknown attribution. It is evaluated with hidden synthetic labels. It cannot be used as an identity flag on incoming data.

Compare `gained` and `lost` against the original Block891 estimate. The second pair of columns uses the Linked replacement on the ordinary association in Refit896. Counts for the same clips remain paired, including cases in which the provisional comparison became earlier but less accurate.
