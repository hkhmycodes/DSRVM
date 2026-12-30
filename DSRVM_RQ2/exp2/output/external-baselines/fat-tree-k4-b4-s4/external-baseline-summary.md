# DSRVM external-baseline comparison

- Topology: k=4, seed=4, batch size=4
- Atomic workload SHA-256: 655b45ec4ed11e048eccb3fe0f0630304b2e26b905ae0a06cca0a722c44e137c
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
| flash | 0.32756211000014446 | 0.36372495500108926 | 59.734375 |
| apkeep | 5.610680392001086 | 5.821297193999271 | 2364.62109375 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 10.451154 | 12.813960999999999 | 1.960733 | False |
| 2 | impact-restore | 2.875524 | 3.788719 | 1.376315 | False |
| 3 | loop-insert | 38.845473 | 48.951107 | 0.316073 | True |
| 4 | unrelated-update | 1.541146 | 3.020524 | 0.249922 | True |
| 5 | unrelated-restore | 1.416915 | 2.332307 | 0.248581 | True |
| 6 | loop-remove | 1.978038 | 2.095237 | 1.224814 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 246.941 | 0.0 | 0.0 |
| 2 | 132.432 | 0.0 | 0.0 |
| 3 | 156.282 | 0.0 | 0.0 |
| 4 | 129.734 | 0.0 | 0.0 |
| 5 | 162.646 | 0.0 | 0.0 |
| 6 | 134.677 | 0.0 | 0.0 |
| 7 | 161.943 | 0.0 | 0.0 |
| 8 | 121.994 | 0.0 | 0.0 |
| 9 | 100.53 | 0.0 | 0.0 |
| 10 | 138.832 | 0.0 | 0.0 |
| 11 | 81.512 | 0.0 | 0.0 |
| 12 | 128.88 | 0.0 | 0.0 |
| 13 | 95.872 | 0.0 | 0.0 |
| 14 | 112.001 | 0.0 | 0.0 |
| 15 | 116.061 | 0.0 | 0.0 |
| 16 | 121.981 | 0.0 | 0.0 |
| 17 | 180.287 | 0.0 | 0.0 |
| 18 | 199.311 | 0.0 | 0.0 |
| 19 | 190.22 | 0.0 | 0.0 |
| 20 | 136.65 | 0.0 | 0.0 |
| 21 | 564.308 | 0.0 | 1.0 |
| 22 | 175.897 | 0.0 | 0.0 |
| 23 | 112.296 | 0.0 | 0.0 |
| 24 | 144.43 | 0.0 | 0.0 |
| 25 | 114.357 | 0.0 | 0.0 |
| 26 | 101.579 | 0.0 | 0.0 |
| 27 | 101.995 | 0.0 | 0.0 |
| 28 | 138.834 | 0.0 | 0.0 |
| 29 | 93.654 | 0.0 | 0.0 |
| 30 | 98.343 | 0.0 | 0.0 |
| 31 | 134.583 | 0.0 | 0.0 |
| 32 | 74.87 | 0.0 | 0.0 |
| 33 | 100.255 | 0.0 | 0.0 |
| 34 | 80.779 | 0.0 | 0.0 |
| 35 | 83.764 | 0.0 | 0.0 |
| 36 | 73.563 | 0.0 | 0.0 |
| 37 | 97.812 | 0.0 | 0.0 |
| 38 | 77.525 | 0.0 | 0.0 |
| 39 | 93.625 | 0.0 | 0.0 |
| 40 | 86.503 | 0.0 | 0.0 |
| 41 | 97.063 | 0.0 | 0.0 |
| 42 | 133.651 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.2665935 | 0.376315 | 0.383487 |
| atomic-loop | loop | incremental-fec | 0.484254 | 0.662089 | 0.730513 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.087316 | 0.138399 | 0.16658 |
| apkeep-primitive-loop | loop | incremental-fec | 0.22297699999999998 | 0.33474 | 0.431976 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
