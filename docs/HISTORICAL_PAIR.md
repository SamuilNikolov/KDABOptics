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

## Results

[Historical900](metrics/historical_900/summary.csv) reconciled 28,512 first-response comparisons. There were 24 reused synthetic clips and 12 report draws per clip in each cell. The two middle methods use the same Linked refit but differ in how they handle a competing optical match. Counts require the correct synthetic correspondence, a quiet matched control, agreement in direction and at most 5 m vector error within 2 s. Each row has 288 opportunities.

| Measurement errors | Side step | Ordinary Linked | Historical Linked | Recent anchors | Historical median error among signed responses |
|---|---:|---:|---:|---:|---:|
| Nominal | 25 m | 182 | 286 | 281 | 1.85 m |
| Fast | 25 m | 107 | 173 | 173 | 2.55 m |
| Doubling | 25 m | 115 | 171 | 168 | 4.31 m |
| Nominal | 50 m | 188 | 287 | 284 | 1.86 m |
| Fast | 50 m | 167 | 258 | 258 | 2.81 m |
| Doubling | 50 m | 102 | 155 | 154 | 4.76 m |

For the 25 m lateral intervention, all 226 additional successful measurements had competition somewhere in their comparison segment. The heavy-rain subset increased from 57 to 114 of 144. For the 50 m fast case all 288 had a raw response under either association policy. The historical calculation recovered 90 previously unverified correspondences in the offline audit. The median time since a unique anchor was 0.80 s for its signed responses. This is an improvement in preserving usable evidence during an association conflict. It does not resolve a live identity conflict.

Across eight non-control spatial conditions and three measurement profiles the historical Linked approach gained 937 and lost zero against ordinary Linked, increasing from 1,861 to 2,798 successful measurements in 6,912 opportunities. Of these, 2,763 were provisional, including 938 with competition. The recent-anchor requirement gained 896 and lost 56, for 2,701 successes. We observed no retained wrong track in these runs. These single-report simulations do not exercise a coordinated swap of two genuine tracks.

The added sensitivity has a cost. During error doubling the unchanged, delayed and radial-only controls went from 2, 1 and 6 raw indications to **3, 3 and 10** out of 288 respectively. All three stayed quiet under nominal and fast conditions. The 25 m fast case still missed the accuracy target in 115 of 288 opportunities. Keep the historical comparison separate from any operational alert or identity decision. This is a development result on repeated synthetic tracks.
