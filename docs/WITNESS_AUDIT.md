# Audit the timestamps attached to one camera session

Use this offline check before interpreting a possible position discrepancy. It compares the declared position time with a second time that is supposed to describe the same state. The camera decision still receives only the original data. No network, automatic timing correction or change to tower defaults is involved.

## Quick check

```powershell
python -B -m airwatch.witness_audit --demo jump
python -B -m airwatch.witness_audit --demo gaps
python -B -m unittest airwatch.test_witness_audit
Get-Content -LiteralPath 'Results/private-episode.jsonl' | python -B -m airwatch.witness_audit
```

The final command needs a private [image session](IMAGE_SESSION.md) file. Use the new command for extended files. The original reader expects the original schema. One report can look like this in local seconds and metres.

```json
{"release":1.5,"api":1.2,"sample":1.0,"time_source":"position","point":[980,2,23],"velocity":[55,0,0],"witness":{"sample":0.95,"arrival":1.4,"source":"independent_state"}}
```

Keep the original delivery order. Use one local time base for report release, frame arrival, exposure, both sample times and witness arrival. Add the witness to its own report only. Use `null` or omit it if unavailable. Record the original witness arrival even when late. Keep camera rows unchanged. Do not send aircraft identifiers or add them to these records.

Use `independent_state` only if the time refers to this position measurement and was preserved independently of the declared epoch through any caching. Mark a copy of the declared clock as `report`, the snapshot time as `api`, local delivery time as `receipt`, or unresolved provenance as `unknown`. The software cannot verify this claim. Check source documentation and clock alignment separately.

## Read the output

The `image_session` block preserves the original audit. The additional `witness` block counts each report once, in order of precedence.

1. Missing witness.
2. Unusable declared time, including a missing position stamp, a different time source or a sample after the API snapshot. The original reader can accept a sample between snapshot and release and count it under `after_api`.
3. Witness delivered after release. No retroactive comparison is made.
4. Witness sample later than its own delivery.
5. Source other than independent state time.
6. Comparable by the above checks.

For comparable samples, inspect declared minus witness time in seconds. Every noncomparable report breaks the sequence. Repetition or retreat on either clock, or a release gap over two seconds, starts a new sequence. A jump is an absolute change in the offset of at least 250 ms between usable neighbors. The threshold is descriptive. It is equivalent to 15 m at 60 m/s under constant velocity. The summary also counts exact matches to the report, API and delivery times. Equality can indicate a copied or rounded time, or genuine agreement. A long sequence of distinct values still needs external provenance checks.

| Synthetic demo | Comparable out of 11 | What the check found |
|---|---:|---|
| equal | 11 | All identical to declared times, check the source |
| copied | 0 | All 11 labeled report copies |
| jump | 11 | One 350 ms offset change and one backward step of a clock |
| gaps | 6 | Three late, two absent, longest usable run of two |

All four examples give the same original visual audit. No clock status establishes spoofing or verifies a feed. The [asynchronous experiment](CLOCK_OFFSETS.md) illustrates the risk of treating missing evidence as a valid age correction.
