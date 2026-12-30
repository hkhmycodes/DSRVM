# DSRVM external-baseline comparison

- Topology: k=8, seed=4, batch size=4
- Atomic workload SHA-256: 141b2c324628fbf4687d352fbb70a069832dc6bab79dcc493db602116e66165a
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
| flash | 0.6064552409989119 | 0.6196799800000008 | 75.1328125 |
| apkeep | 5.791067248999752 | 6.00227465900025 | 2386.0703125 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 17.369896 | 32.297301 | 29.913567 | False |
| 2 | impact-restore | 13.162022 | 14.748536999999999 | 22.263385 | False |
| 3 | loop-insert | 46.140581 | 47.6332 | 3.103574 | True |
| 4 | unrelated-update | 4.747422 | 6.768261 | 2.949529 | True |
| 5 | unrelated-restore | 4.50971 | 4.8074509999999995 | 2.936565 | True |
| 6 | loop-remove | 5.387204 | 5.645024 | 15.514229 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 336.711 | 0.0 | 0.0 |
| 2 | 135.197 | 0.0 | 0.0 |
| 3 | 170.159 | 0.0 | 0.0 |
| 4 | 77.111 | 0.0 | 0.0 |
| 5 | 165.613 | 0.0 | 0.0 |
| 6 | 84.545 | 0.0 | 0.0 |
| 7 | 203.187 | 0.0 | 0.0 |
| 8 | 97.496 | 0.0 | 0.0 |
| 9 | 86.642 | 0.0 | 0.0 |
| 10 | 200.453 | 0.0 | 0.0 |
| 11 | 78.285 | 0.0 | 0.0 |
| 12 | 122.748 | 0.0 | 0.0 |
| 13 | 101.115 | 0.0 | 0.0 |
| 14 | 75.3 | 0.0 | 0.0 |
| 15 | 69.874 | 0.0 | 0.0 |
| 16 | 72.526 | 0.0 | 0.0 |
| 17 | 100.338 | 0.0 | 0.0 |
| 18 | 96.952 | 0.0 | 0.0 |
| 19 | 149.883 | 0.0 | 0.0 |
| 20 | 81.97 | 0.0 | 0.0 |
| 21 | 548.197 | 0.0 | 1.0 |
| 22 | 199.293 | 0.0 | 0.0 |
| 23 | 141.823 | 0.0 | 0.0 |
| 24 | 203.458 | 0.0 | 0.0 |
| 25 | 109.003 | 0.0 | 0.0 |
| 26 | 133.491 | 0.0 | 0.0 |
| 27 | 148.542 | 0.0 | 0.0 |
| 28 | 97.673 | 0.0 | 0.0 |
| 29 | 73.723 | 0.0 | 0.0 |
| 30 | 82.187 | 0.0 | 0.0 |
| 31 | 133.328 | 0.0 | 0.0 |
| 32 | 92.206 | 0.0 | 0.0 |
| 33 | 106.535 | 0.0 | 0.0 |
| 34 | 60.544 | 0.0 | 0.0 |
| 35 | 55.988 | 0.0 | 0.0 |
| 36 | 51.177 | 0.0 | 0.0 |
| 37 | 66.441 | 0.0 | 0.0 |
| 38 | 151.248 | 0.0 | 0.0 |
| 39 | 78.586 | 0.0 | 0.0 |
| 40 | 56.493 | 0.0 | 0.0 |
| 41 | 70.199 | 0.0 | 0.0 |
| 42 | 56.127 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.6733115000000001 | 0.784147 | 0.844523 |
| atomic-loop | loop | incremental-fec | 1.3824135 | 1.489725 | 1.565312 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.195598 | 0.314127 | 0.328012 |
| apkeep-primitive-loop | loop | incremental-fec | 0.8574269999999999 | 1.162888 | 1.296451 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
