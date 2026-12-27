# When the state becomes fresh again

The [continuous-shift test](RETURN.md) revisits ordinary sensitivity and tests multiple short interruptions on a new timing split.

**Without a position measurement timestamp, allowing for a temporary age change reduced false indications but delayed some correct decisions.** With the same short calibration design, the timing model increased strict hits from 269 to 296 of 2,400 shifts (+1.13 percentage points, paired SE 0.72) versus the plain model. Responses on 1,200 unshifted controls fell from 26 to 13 (−1.08 points, SE 0.39). Hits within six seconds fell from 255 to 231 (−1.00 points, SE 0.63). The modest hit gain remains uncertain.

[Results by condition, size and offset](metrics/pulse/rebound.csv) · [Frozen calibration](metrics/pulse/rebound.json) · [Separate measurement clock comparison](FINE.md)

## Held results

Each entry gives strict hits out of 2,400 shifts followed by responses on 1,200 unshifted controls. Reference uses the existing camera path and level check. Plain and Brief use the short calibration. Mixed and Camera below use the wide calibration.

| State age | Reference | Plain | Brief | Mixed | Camera |
|---|---:|---:|---:|---:|---:|
| Ordinary | 757 / 1 | 480 / 0 | 310 / 0 | 201 / 0 | 319 / 0 |
| Temporary | 242 / 154 | 269 / 26 | 296 / 13 | 244 / 9 | 317 / 14 |
| Drift | 211 / 165 | 262 / 30 | 280 / 15 | 229 / 10 | 277 / 16 |
| Outage | 190 / 96 | 210 / 26 | 233 / 15 | 176 / 11 | 237 / 18 |
| Position | 241 / 156 | 266 / 27 | 305 / 12 | 250 / 9 | 314 / 14 |
| Jitter | 152 / 110 | 233 / 34 | 249 / 40 | 214 / 20 | 268 / 49 |
| Reverse | 270 / 38 | 245 / 20 | 287 / 16 | 215 / 11 | 274 / 12 |
| Sustained | 165 / 367 | 226 / 40 | 195 / 52 | 180 / 13 | 192 / 21 |
| Recovery | 192 / 86 | 216 / 42 | 190 / 44 | 181 / 14 | 184 / 17 |

The learned camera score with wide calibration improved strict hits on temporary age by 3.13 points (SE 0.88) over the reference. Control responses fell 11.67 points (SE 0.99). Against its motion-only feature counterpart it gained 1.63 points (SE 0.38), with 14 control responses versus seven. Both require optical support. Of its 317 hits, 237 arrived within six seconds. It measured 23, 49, 115 and 130 shifts within tolerance at 15, 25, 40 and 60 m respectively, with 600 opportunities per size. These comparisons are exploratory.

**The ordinary case lost 438 hits with the learned camera rule.** A conservative rule can avoid many false indications simply by withholding decisions. The jitter condition still generated 49 control responses, above the nominal 2% target. A camera-supported displacement cannot by itself establish its cause. We retain the existing defaults.

## Experiment

We replay a 1 Hz snapshot and a keyed side receiver against the delivered optical observations. The underlying state initially trails emission by about a quarter of a second with jitter. It can age by an additional 100–750 ms for 1.5–4.5 seconds before returning to ordinary age. Neither receipt carries that change. We keep the original association, duplicate rejection, packet loss and dropout. No independent measurement timestamp is available here.

The shift lasts through the end of the clip. Its size is 15, 25, 40 or 60 m, starting two seconds before, at or two seconds after the nominal timing change. Each timing draw produces an unshifted control and both directions along travel. The receiver and simulated camera are local. No traffic is transmitted.

* **Ordinary** has no extra ageing. **Temporary** changes the age of both position and velocity.
* **Drift** adds a speed bias with either sign that builds to 0.75–3.25 m/s over two seconds. **Outage** removes 2.5 seconds of side receiver observations.
* **Position** keeps velocity current. **Jitter** increases the underlying timing jitter from 90 to 162 ms before clipping. **Reverse** makes an old state temporarily fresh.
* **Sustained** leaves the extra age in place. **Recovery** starts old and clears it once.

## Models

At each release take the last 5–12 contiguous fixes associated with the same camera track. Subtract the integrated reported velocity from along-track travel. Difference the residuals to remove any constant position offset. Use a correlated error model for position, timing jitter, integrated velocity and speed bias. A persistent displacement adds an impulse to one increment. The candidate split must have at least two fixes on either side.

The plain model assumes a constant mean state age. The brief model gives 25% prior weight to constant age and 75% to one temporary excursion. The mixed model uses 25%, 40% and 35% for constant, temporary and sustained changes. The temporary bank covers contiguous subsets spanning at most five observed seconds, including windows truncated at either end. The sustained bank covers all suffixes. Both include both signs of 150, 300, 450, 600 and 750 ms multiplied by the along-track speed. These are model assumptions. At constant speed, a permanent 600 ms age increase and a 24 m backward shift at 40 m/s can give identical inputs.

For each timing explanation integrate over a zero-centered Gaussian displacement with standard deviation 35 m and a uniform choice of split. Compare its evidence with zero displacement under the same timing distribution. Report the posterior mean under the displacement model. At the most probable split compare delivered directions with the integrated flight path. Require at least 7 m estimated magnitude, projected strength above 0.3, gain above 0.15 and positive path support from at least half the post-split rays.

The learned rules fit pooled logistic scores for verified post-onset signed estimates within 5 m. Motion and camera rules both use the mixed model's distance and require the same optical support. The camera rule includes additional optical residual features. The chooser takes the highest camera score among the three fits **at the same release**. The input features exclude the true switch, decision time, absolute timestamp, labels and identity. No method can select a later, better-looking response.

## Calibration and scoring

The first 36 development seeds train the learned models on 14 development clips. The next 36 calibrate all methods. The short calibration uses the maximum control statistic over the first four conditions and every prefix for each clip and seed. Wide calibration adds sustained ageing and recovery. The logistic fit uses those six conditions. Position, jitter and reverse are held out from both stages. Missing responses count as negative infinity. Require the first score strictly above rank ceil(505 × 0.98) among 504 sorted maxima. The 2% development target does not guarantee a similar rate elsewhere.

The held evaluation covers ten other clips and 120 new timing draws with all three paired arms. Strict hits require correct direction, distance within 5 m, a verified first response on a shifted report and no response on the matched control. A missed or premature response earns no credit. Ahead and behind count strict hits out of 1,200 each per condition. Errors average over all verified post-onset responses. Paired standard errors keep all clips, methods, timing variants and arms together in ten complete twelve-seed blocks. The same optical scenes recur across studies. Uncertainty concerns simulated timing draws on those scenes.

We cross-checked 378 development histories against the original track revision pipeline. All 31 first reference responses agreed in occurrence, early status, optical verification and signed distance. The separate model cache retains silent histories. The held experiment comprises 32,400 histories capped at 16 simulated seconds each, with shared scenes and interventions.

## Local reproduction

Run in the Airwatch environment with a fresh output folder. Keep observations and intermediate fits local. Omit `--freeze` to use the published calibration.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.rebound_trials "$r/Cadence836" "$r/Rebound" --until $until
python -m airwatch.rebound_cache "$r/Rebound" --until $until
python -m airwatch.rebound_results "$r/Rebound" "$r/rebound.csv" --freeze "$r/rebound.json"
python -m unittest airwatch.test_rebound
```

Generating the 192 checkpoints and processing their prefixes took about 7 minutes 52 seconds of elapsed wall time with overlapping workers. The CSV reports paired differences versus the reference and, within calibration group, versus plain, mixed and motion. Comparisons on the reference row itself use short calibration.
