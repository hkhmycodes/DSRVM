# DSRVM external-baseline comparison

- Topology: k=16, seed=1, batch size=4
- Atomic workload SHA-256: a86639e6b9c2d54d241f3197a962263bc7169af8aba7e2c3506756ba1215c562
- Warmups / measured repeats: 1 / 5

## Comparability protocol

| Tool | Property | Update unit | Verdict scope |
|---|---|---|---|
| DSRVM | Loop + reachability | Atomic batch or one rule, matching each derived workload | Full per-class; endpoint reachability projected to edge switches |
| Flash | Loop | Atomic multi-rule batch | Native EarlyDetector event detection plus full-snapshot boolean oracle |
| APKeep | Loop detection | Primitive one-rule events; replace split remove/add | Affected-update loop witnesses, not a full-state snapshot API |

APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun is excluded from the active baseline set because its live incremental results disagreed with the independent final-FIB verification on the k=4 smoke workload; its diagnostic artifacts are retained separately.

## Correctness checks

### flash-vs-dsrvm
- {"incremental-fec": {"compared_property": "boolean loop presence", "mismatches": [], "snapshot_count": 7, "status": "match"}, "incremental-safe-set": {"compared_property": "boolean loop presence", "mismatches": [], "snapshot_count": 7, "status": "match"}}

### apkeep
- Status: **scope-limited**

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| flash | 2.9570303079999576 | 3.076142900999912 | 374.515625 |
| apkeep | 10.847464091000802 | 11.457065787999454 | 2590.95703125 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 53.274616 | 54.488103 | 261.957739 | False |
| 2 | impact-restore | 19.154719 | 28.471729 | 224.231338 | False |
| 3 | loop-insert | 53.610607 | 62.075389 | 6.912099 | True |
| 4 | unrelated-update | 9.701083 | 13.8679 | 6.832899 | True |
| 5 | unrelated-restore | 8.671544 | 11.229837999999999 | 8.473587 | True |
| 6 | loop-remove | 9.042937 | 14.666234 | 211.876217 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 356.441 | 0.0 | 0.0 |
| 2 | 126.329 | 0.0 | 0.0 |
| 3 | 202.961 | 0.0 | 0.0 |
| 4 | 81.778 | 0.0 | 0.0 |
| 5 | 196.335 | 0.0 | 0.0 |
| 6 | 69.216 | 0.0 | 0.0 |
| 7 | 218.555 | 0.0 | 0.0 |
| 8 | 95.116 | 0.0 | 0.0 |
| 9 | 164.166 | 0.0 | 0.0 |
| 10 | 201.758 | 0.0 | 0.0 |
| 11 | 109.951 | 0.0 | 0.0 |
| 12 | 117.824 | 0.0 | 0.0 |
| 13 | 123.902 | 0.0 | 0.0 |
| 14 | 107.501 | 0.0 | 0.0 |
| 15 | 86.536 | 0.0 | 0.0 |
| 16 | 99.559 | 0.0 | 0.0 |
| 17 | 149.283 | 0.0 | 0.0 |
| 18 | 91.099 | 0.0 | 0.0 |
| 19 | 134.995 | 0.0 | 0.0 |
| 20 | 115.725 | 0.0 | 0.0 |
| 21 | 637.535 | 0.0 | 1.0 |
| 22 | 207.029 | 0.0 | 0.0 |
| 23 | 181.751 | 0.0 | 0.0 |
| 24 | 161.397 | 0.0 | 0.0 |
| 25 | 94.748 | 0.0 | 0.0 |
| 26 | 149.139 | 0.0 | 0.0 |
| 27 | 133.852 | 0.0 | 0.0 |
| 28 | 113.139 | 0.0 | 0.0 |
| 29 | 80.812 | 0.0 | 0.0 |
| 30 | 74.549 | 0.0 | 0.0 |
| 31 | 284.887 | 0.0 | 0.0 |
| 32 | 92.159 | 0.0 | 0.0 |
| 33 | 153.176 | 0.0 | 0.0 |
| 34 | 97.154 | 0.0 | 0.0 |
| 35 | 162.348 | 0.0 | 0.0 |
| 36 | 73.143 | 0.0 | 0.0 |
| 37 | 108.135 | 0.0 | 0.0 |
| 38 | 74.589 | 0.0 | 0.0 |
| 39 | 87.242 | 0.0 | 0.0 |
| 40 | 69.801 | 0.0 | 0.0 |
| 41 | 86.705 | 0.0 | 0.0 |
| 42 | 85.079 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 3.654985 | 3.969951 | 4.410151 |
| atomic-loop | loop | incremental-fec | 10.0022475 | 12.110934 | 12.266101 |
| apkeep-primitive-loop | loop | incremental-safe-set | 1.0737044999999998 | 1.554909 | 1.74847 |
| apkeep-primitive-loop | loop | incremental-fec | 8.489323500000001 | 18.207518 | 19.78641 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
