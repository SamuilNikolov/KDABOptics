# What if the camera loses the aircraft at the instant the report jumps?

[Recorded877](JOINT_CHANGE.md) showed a sharp loss of sensitivity when a 0.4 s blackout straddled an injected shift. The 25 m lateral change fell from 206 signed Joint5 indications to 50 in 288 synthetic replays. Every attached estimate disappeared. The tests below are additional **development work** prompted by that result. They leave the previously frozen validation policies unchanged.

## One attempt on return

Use position reports at 5 Hz. Look for six consecutive paired bearings, one or two reports with no optical measurement, then three consecutive paired bearings. Require the same track, association epoch and camera origin on each side. An invalid position, report separation above 300 ms, or a gap above 650 ms between observed endpoints on either measurement clock cancels the comparison. No interpolation is used. The method does not re-identify the aircraft after a broken association.

At the third returning sample, compute an optical jump from the nine visible samples using their actual packet times and the same quadratic [contrast](REPORT_STEPS.md). The reported position enters these residuals. The optical jump measures a change in disagreement and cannot establish independent 3D coordinates. Search the uninterrupted position stream only for a possible report onset, from the first missing bearing to the first returning bearing. Choose the largest scatter-adjusted report jump. Retain the optical time bracket separately from the narrower report bracket.

| Rule | Additional requirements, cumulative |
|---|---|
| Contrast | At least two prior reports inside the angular gate, optical score at least 4 and cosine above 0.7 between jump and post-gap mean |
| Timed | Report jump score at least 5 after allowing ±250 ms of motion |
| Guarded | Agreement with the projected report jump within the larger of three contrast noise scales and 35% of report jump size |
| Strict | At least four prior reports in gate, guarded time score at least 6 and optical score at least 5 |

Both jump measures share report data. They must not be treated as two independent votes. Errors in the retained identity, camera alignment, report timing or local motion fit may all produce a misleading estimate.

## Tests

Occlusion884 uses 20 matched draws on each of the five analytical circuits, separately for each of eight settings, including fast and slow 6 m position errors, changes in timing and combined disturbances. Mask one or two optical measurements near each five-second boundary. Count possible comparisons, usable gaps and false responses separately. The combined setting already includes one-second losses. Skip intervals overlapping those losses but keep them in the number scheduled. These are repeatable stress tests with known continuity and artificial gap frequency.

Occlusion885 uses the original 24 synthetic 720p clips and 12 report draws. Mask 0.2 s starting at onset, 0.4 s centered at onset, 0.4 s starting at onset, or a full two seconds centered at onset. Preserve all preceding and returning observations. Measure the first candidate after onset without searching for a more favorable match. Audit all visible frames from the beginning to the end of the gap fit against the withheld reference. The clock for these results is the exposure clock, before transport and buffering.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_occluded_change
python -m airwatch.occlusion_controls "$r/Occlusion884" --until $until
python -m airwatch.occlusion_recorded "$r/Cadence836" "$r/Occlusion885" --until $until
```

### Audit

The control table counts gaps at each scheduled boundary once in the `lost=0` total and again in the corresponding one- or two-bearing subgroup. Compare responses per scheduled interruption or per usable interruption. These counts are not estimates of real hourly false alarm rates.

For each image arm, `eligible` requires a gap fit after onset and `verified` requires at least one fully attributed fit. `quiet` requires a verified opportunity in the matching unchanged stream with no pre- or post-onset indication. The first post-onset indication must have verified optical support and a quiet control to count as `checked`. A signed response further requires the first altered packet inside the optical bracket and the correct transverse half-plane. The unchanged, delay-only, pure radial and gradual drift arms receive no abrupt transverse change credit. Keep their raw indications as diagnostics. The `prompt5` condition requires both an error at most 5 m and a decision by one second. This is a study of the gap comparison itself. It does not add these response counts to earlier Joint5 counts.

```powershell
python -m airwatch.occlusion_report controls "$r/Cadence836" "$r/Occlusion884" --publish "$r/Occlusion884Tables"
python -m airwatch.occlusion_report recorded "$r/Cadence836" "$r/Occlusion885" --publish "$r/Occlusion885Tables"
```

## Unchanged controls

The [Occlusion884 control archive](metrics/occlusion_884/summary.csv) contains 118,240 scheduled gaps, 14,780 per condition. The combined condition allowed 11,160 fits because longer omissions overlapped other scheduled gaps. All other conditions allowed 14,780 fits. The comparison thresholds are nested.

| Noise setting | Contrast | Timed | Guarded | Strict |
|---|---:|---:|---:|---:|
| Matched | 1 | 0 | 0 | 0 |
| Larger | 276 | 0 | 0 | 0 |
| Slow 6 m | 0 | 0 | 0 | 0 |
| Fast 6 m | 2,774 | 3 | 0 | 0 |
| Rough bearing | 554 | 0 | 0 | 0 |
| Switching noise | 190 | 13 | 12 | 3 |
| Clock | 52 | 0 | 0 | 0 |
| Combined | 796 | 9 | 4 | 0 |

Optical contrast alone responded to 18.8% of the fast 6 m controls. Guarded removed those responses. Switching noise still produced three Strict responses. Even a strong gap fit cannot establish the cause of a discrepancy. The [receiver](SOURCE_HEALTH.md) exposes all four as diagnostic fields without extending the continuous alert across gaps.

## Image replay with missing bearings

The [Occlusion885 image archive](metrics/occlusion_885/summary.csv) reconciles 41,472 comparisons. Each row below uses 288 opportunities. A 0.4 s interval centered on the displacement is the main interruption condition.

| Change | Guarded fit available | Guarded signed | Guarded within 5 m by 1 s | Strict signed | Strict within 5 m by 1 s |
|---|---:|---:|---:|---:|---:|
| Lateral 25 m | 195 | 191 | 130 | 185 | 130 |
| Lateral 10 m | 234 | 29 | 14 | 2 | 0 |
| Vertical 10 m | 245 | 29 | 8 | 0 | 0 |

At 25 m, 93 trials lacked any eligible fit. Of 193 Guarded responses, two lacked a quiet and verified control. The remaining 191 correctly bracketed the first altered report. Their median transverse error was 3.83 m at a median 0.65 s delay. Strict gave the same 130 prompt accurate responses in this condition and fewer false responses on the separate long controls. It sacrificed sensitivity to small shifts. The gap measurement and Joint5 operate with different support requirements. Their counts cannot be summed to estimate overall recovery.

The timing of the obstruction changes the result. For the same 25 m shift, hiding just 0.2 s from onset gave 192 signed Guarded responses, 179 within 5 m by one second. Hiding 0.4 s starting at onset gave 191 and 139. Hiding two seconds gave no fit. Across all masks, Guarded gave no raw response to unchanged positions, delay alone, a 150 m radial displacement or gradual growth of 2 m/s. Growth and depth need other measurements. Zero responses on these short replays cannot establish a field false alarm rate.
