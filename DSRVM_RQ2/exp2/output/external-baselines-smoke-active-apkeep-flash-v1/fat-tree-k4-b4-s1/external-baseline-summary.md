# DSRVM external-baseline comparison

- Topology: k=4, seed=1, batch size=4
- Atomic workload SHA-256: 55c253236bfb03d096f9effa0d466715d1afdeb61c93f5a95fde55fe976bf9f4
- Warmups / measured repeats: 1 / 3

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
| flash | 0.28132869099863456 | 0.28798918099892035 | 59.46484375 |
| apkeep | 4.79640861200096 | 5.460107146000155 | 2364.78515625 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 8.681641 | 9.74872 | 2.029332 | False |
| 2 | impact-restore | 2.711787 | 2.7593189999999996 | 1.403379 | False |
| 3 | loop-insert | 35.094404000000004 | 35.490455 | 0.341782 | True |
| 4 | unrelated-update | 1.296784 | 1.376806 | 0.248876 | True |
| 5 | unrelated-restore | 1.230464 | 1.411029 | 0.214091 | True |
| 6 | loop-remove | 1.7392059999999998 | 1.851597 | 1.123608 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 231.04 | 0.0 | 0.0 |
| 2 | 349.449 | 0.0 | 0.0 |
| 3 | 153.678 | 0.0 | 0.0 |
| 4 | 116.275 | 0.0 | 0.0 |
| 5 | 202.392 | 0.0 | 0.0 |
| 6 | 123.827 | 0.0 | 0.0 |
| 7 | 145.46 | 0.0 | 0.0 |
| 8 | 139.43 | 0.0 | 0.0 |
| 9 | 76.382 | 0.0 | 0.0 |
| 10 | 237.113 | 0.0 | 0.0 |
| 11 | 83.161 | 0.0 | 0.0 |
| 12 | 98.644 | 0.0 | 0.0 |
| 13 | 87.351 | 0.0 | 0.0 |
| 14 | 92.228 | 0.0 | 0.0 |
| 15 | 158.845 | 0.0 | 0.0 |
| 16 | 90.689 | 0.0 | 0.0 |
| 17 | 94.642 | 0.0 | 0.0 |
| 18 | 118.598 | 0.0 | 0.0 |
| 19 | 173.053 | 0.0 | 0.0 |
| 20 | 142.149 | 0.0 | 0.0 |
| 21 | 535.819 | 0.0 | 1.0 |
| 22 | 153.233 | 0.0 | 0.0 |
| 23 | 102.547 | 0.0 | 0.0 |
| 24 | 80.922 | 0.0 | 0.0 |
| 25 | 75.493 | 0.0 | 0.0 |
| 26 | 98.507 | 0.0 | 0.0 |
| 27 | 95.777 | 0.0 | 0.0 |
| 28 | 131.655 | 0.0 | 0.0 |
| 29 | 104.026 | 0.0 | 0.0 |
| 30 | 97.853 | 0.0 | 0.0 |
| 31 | 114.871 | 0.0 | 0.0 |
| 32 | 84.459 | 0.0 | 0.0 |
| 33 | 117.731 | 0.0 | 0.0 |
| 34 | 100.314 | 0.0 | 0.0 |
| 35 | 85.746 | 0.0 | 0.0 |
| 36 | 76.795 | 0.0 | 0.0 |
| 37 | 99.976 | 0.0 | 0.0 |
| 38 | 87.94 | 0.0 | 0.0 |
| 39 | 67.005 | 0.0 | 0.0 |
| 40 | 71.981 | 0.0 | 0.0 |
| 41 | 75.686 | 0.0 | 0.0 |
| 42 | 102.831 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.237392 | 0.314419 | 0.314419 |
| atomic-loop | loop | incremental-fec | 0.483421 | 0.790877 | 0.790877 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.0645635 | 0.123519 | 0.198164 |
| apkeep-primitive-loop | loop | incremental-fec | 0.175254 | 0.266216 | 0.393029 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
