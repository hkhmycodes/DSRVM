# DSRVM external-baseline comparison

- Topology: k=8, seed=3, batch size=4
- Atomic workload SHA-256: 9e6187665f71a8925edd7fa0b0a269923a773db711c209371032f1029c2b551e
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
| flash | 0.6140316329983762 | 0.6979145179993793 | 76.4609375 |
| apkeep | 6.19025754500035 | 6.305121802999565 | 2385.15625 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 19.854363 | 23.638599 | 29.085713 | False |
| 2 | impact-restore | 13.084942 | 13.450396 | 21.721783 | False |
| 3 | loop-insert | 47.038028000000004 | 51.372654999999995 | 3.201911 | True |
| 4 | unrelated-update | 5.088139 | 5.956132 | 2.951343 | True |
| 5 | unrelated-restore | 4.643342 | 7.4583010000000005 | 2.941361 | True |
| 6 | loop-remove | 5.423123 | 8.010565 | 16.419188 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 447.498 | 0.0 | 0.0 |
| 2 | 108.064 | 0.0 | 0.0 |
| 3 | 190.351 | 0.0 | 0.0 |
| 4 | 110.014 | 0.0 | 0.0 |
| 5 | 168.018 | 0.0 | 0.0 |
| 6 | 74.602 | 0.0 | 0.0 |
| 7 | 195.735 | 0.0 | 0.0 |
| 8 | 61.385 | 0.0 | 0.0 |
| 9 | 171.115 | 0.0 | 0.0 |
| 10 | 157.629 | 0.0 | 0.0 |
| 11 | 91.733 | 0.0 | 0.0 |
| 12 | 91.839 | 0.0 | 0.0 |
| 13 | 125.898 | 0.0 | 0.0 |
| 14 | 67.455 | 0.0 | 0.0 |
| 15 | 153.318 | 0.0 | 0.0 |
| 16 | 59.539 | 0.0 | 0.0 |
| 17 | 118.761 | 0.0 | 0.0 |
| 18 | 84.926 | 0.0 | 0.0 |
| 19 | 148.266 | 0.0 | 0.0 |
| 20 | 96.759 | 0.0 | 0.0 |
| 21 | 634.115 | 0.0 | 1.0 |
| 22 | 208.065 | 0.0 | 0.0 |
| 23 | 173.162 | 0.0 | 0.0 |
| 24 | 164.155 | 0.0 | 0.0 |
| 25 | 75.584 | 0.0 | 0.0 |
| 26 | 177.932 | 0.0 | 0.0 |
| 27 | 124.529 | 0.0 | 0.0 |
| 28 | 129.9 | 0.0 | 0.0 |
| 29 | 105.535 | 0.0 | 0.0 |
| 30 | 116.655 | 0.0 | 0.0 |
| 31 | 160.064 | 0.0 | 0.0 |
| 32 | 86.588 | 0.0 | 0.0 |
| 33 | 99.347 | 0.0 | 0.0 |
| 34 | 78.428 | 0.0 | 0.0 |
| 35 | 52.991 | 0.0 | 0.0 |
| 36 | 58.054 | 0.0 | 0.0 |
| 37 | 63.638 | 0.0 | 0.0 |
| 38 | 59.463 | 0.0 | 0.0 |
| 39 | 50.556 | 0.0 | 0.0 |
| 40 | 38.038 | 0.0 | 0.0 |
| 41 | 65.502 | 0.0 | 0.0 |
| 42 | 50.964 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.6803669999999999 | 0.728181 | 0.737935 |
| atomic-loop | loop | incremental-fec | 1.438409 | 1.594885 | 1.808106 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.201368 | 0.312498 | 0.385822 |
| apkeep-primitive-loop | loop | incremental-fec | 0.884285 | 1.709088 | 2.233428 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
