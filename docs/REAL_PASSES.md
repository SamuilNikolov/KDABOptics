# Four new real aircraft passes

The [weather transfer follow-up](WEATHER_TRANSFER.md) compares a larger classifier, location-held-out training and silhouette agreement on this same footage, plus three poor-visibility photographs.

We sampled 2,598 frames across four full recordings. On 55 manually marked frames the [unchanged hybrid](HYBRID_REPLAY.md) located 45 targets, 42 with the airplane detector and three with motion fallback. On 35 of those 45 frames the type tracker had no overlapping proposal. The original join returned no types on the 45 hits.

| Input to the silhouette classifier | Agreement | Wrong family | Withheld | Typed on another box |
|---|---:|---:|---:|---:|
| Original join | 0 | 0 | 45 | 0 |
| Highest score when available | 19 | 18 | 8 | 2 |
| Single frame with score and margin | 9 | 6 | 30 | 1 |
| Recent votes | 3 | 1 | 41 | 0 |
| Recent votes without motion input | 4 | 2 | 39 | 0 |
| Recent votes at three crop sizes | 5 | 0 | 40 | 0 |

Only the Portland clip specifies the trained 737-900 series. There the three-size vote returned B739 at three of 14 located checks. Two other agreements were family only, one each in Birmingham and Bucharest. The 10 localization misses include three boxes outside the target. Typed boxes in that group are reported separately. **Five agreements in heavily correlated frames are insufficient to select a production model.** No default changed.

[Per-clip results](metrics/pulse/real_passes.csv) · [Sampling points](../airwatch/pass_checks.py) · [Voting](../airwatch/pass_vote.py) · [Replay](../airwatch/pass_trial.py)

## Media

We analyzed local copies of the original Wikimedia Commons files. The annotations are approximate visible extents estimated from scaled contact sheets. The studies decoded, resized, cropped and scored frames. No audio, original video or extracted imagery is distributed. The linked authors do not endorse this evaluation.

| Alias | Source and credit | Rights | Located |
|---|---|---|---:|
| b739 | [737-900ER departure, Portland](https://commons.wikimedia.org/wiki/File:United_Airlines_N69826_737-900ER_Takeoff_Portland_Airport_%28PDX%29.webm) by PDX Aviation - HD(ish) Plane Spotting | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 14/15 |
| bhx | [737 arrival, Birmingham](https://commons.wikimedia.org/wiki/File:BY7111_TUI_737_G-TAWC_arrival_into_BHX_from_Funchal.webm) by Ethan's Photography82 | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 11/16 |
| bre | [737 taxi, Bremen](https://commons.wikimedia.org/wiki/File:Ryanair_Boeing_737_Bremen_airport.ogv) by Garitzko | Public domain | 13/15 |
| bbu | [A320 sunset landing, Bucharest](https://commons.wikimedia.org/wiki/File:Wizz_Air_Airbus_A320_HA-LPM_sunset_landing_at_Aurel_Vlaicu_%28Baneasa%29.ogv) by Gabinho | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 7/9 |

The sheets used 16 evenly spaced approximate frame indices rounded to a multiple of three. Exclude the empty last Portland view, the heavily obscured last Bremen view, and the two tiny distant Bucharest views plus the last five through fencing. Retain blur, partial frames, changing zoom and strong landing lights. These videos lack measured fixed camera geometry and synchronized reports. An isolated family agreement cannot validate aircraft identity or geographic accuracy.

## Method

The probe receives only the current hybrid proposal and images. It tests the existing paired shape heads on native crops. Single releases require a score of 0.60 with a 0.18 lead. Votes use the same cut on a trailing 1.2 s average of at least four scores with at least 75% winner agreement. Losing the box, a time step over 350 ms or adjacent overlap below 0.35 clears the history. No mask means no current release. The three-size version averages valid predictions at 0.9, 1.0 and 1.1 times box width, requiring two valid scales. The no-motion arm zeroes the change channel. No labels or report positions enter the voting. The sample set intentionally has only two families and no empty-scene control. Evaluate unknown aircraft and new weather before considering changes.

Use the [configured environment](SETUP.md), local Guarded 811 weights, the [generic detector export](COCO_CPU.md) and the four source files renamed to their aliases with original extensions. Run in a fresh directory under Results. The source hashes are in pass_checks.py.

```powershell
$d = 'Results/footage'
foreach ($file in 'b739.webm','bhx.webm','bre.ogv','bbu.ogv') {
    $clip = [IO.Path]::GetFileNameWithoutExtension($file)
    foreach ($mode in 'guarded','supported') {
        python -B -m airwatch.footage "$d/$file" "$d/$clip-$mode.jsonl" --model $mode |
            Set-Content -Encoding utf8 "$d/$clip-$mode-stats.json"
    }
}
python -B -m airwatch.pass_trial "$d" "$d/cpu88.onnx"
python -B -m unittest airwatch.test_pass_vote
```

For a future fixed-camera study, [Patrikar et al., Scientific Data (2025)](https://doi.org/10.1038/s41597-025-04775-6) provide [TartanAviation](https://theairlab.org/tartanaviation/) under [CC BY 4.0](https://github.com/castacks/TartanAviation#license). The [source and catalog audit](TARTAN_CATALOG.md) confirmed the access limitation and measured weather coverage by date. The annotated preview was excluded. Verify aircraft bounds independently before comparing against the same reports used to produce labels.

## Unknown aircraft check

Using the same six operating points on [three earlier recordings](FOOTAGE.md), the detector localized 9/11 A330 checks and 15/24 C182 checks. Neither aircraft belongs to the five trained classes. Each label on a matched box is therefore a false type release. The three-size vote made four such mistakes in 24 opportunities, two on the A330 and one on each C182 pass. Its five agreements on the new recordings cannot be interpreted as high precision on open traffic.

| Method | Wrong on 24 matched boxes | Withheld | Typed elsewhere on 11 misses |
|---|---:|---:|---:|
| Original join | 0 | 24 | 0 |
| Forced when available | 19 | 5 | 1 |
| Single frame | 10 | 14 | 1 |
| Recent votes | 2 | 22 | 0 |
| Without motion | 3 | 21 | 0 |
| Three crop sizes | 4 | 20 | 0 |

The original join had zero paired boxes on these 24 checks, so silence is no evidence that it recognized an unfamiliar aircraft. These are sparse, correlated development samples. They cannot estimate errors per hour. The videos also contain incorrect predictions outside the annotated frames. Keep proposal localization separate from type decisions and do not use the latter as identity evidence.

[Per-pass counts](metrics/pulse/unsupported_passes.csv). To reproduce, use the earlier Guarded 811 replays under the `auto` alias, plus `supported` replays. Run the command above with `--clip delta cve eko`. The source, presentation times and profiles are checked before scoring.
