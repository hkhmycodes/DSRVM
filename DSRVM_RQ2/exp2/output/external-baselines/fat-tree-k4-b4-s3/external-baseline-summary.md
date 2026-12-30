# DSRVM external-baseline comparison

- Topology: k=4, seed=3, batch size=4
- Atomic workload SHA-256: f5aa21e54b58cea4227b33546e8083f53ceed092dcde564206875d2f641c318c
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
| flash | 0.37985945400032506 | 0.4517255179998756 | 59.46484375 |
| apkeep | 6.211537665998549 | 6.9346324280013505 | 2363.14453125 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 11.596183 | 16.54376 | 2.814981 | False |
| 2 | impact-restore | 3.461856 | 4.043201 | 2.16397 | False |
| 3 | loop-insert | 47.606485 | 73.407043 | 0.44413 | True |
| 4 | unrelated-update | 2.04216 | 3.4697329999999997 | 0.402506 | True |
| 5 | unrelated-restore | 1.453729 | 2.305028 | 0.346805 | True |
| 6 | loop-remove | 2.7038889999999998 | 5.208074 | 1.622724 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 329.128 | 0.0 | 0.0 |
| 2 | 167.287 | 0.0 | 0.0 |
| 3 | 240.028 | 0.0 | 0.0 |
| 4 | 174.954 | 0.0 | 0.0 |
| 5 | 242.347 | 0.0 | 0.0 |
| 6 | 155.612 | 0.0 | 0.0 |
| 7 | 199.35 | 0.0 | 0.0 |
| 8 | 112.737 | 0.0 | 0.0 |
| 9 | 95.013 | 0.0 | 0.0 |
| 10 | 203.856 | 0.0 | 0.0 |
| 11 | 131.285 | 0.0 | 0.0 |
| 12 | 182.611 | 0.0 | 0.0 |
| 13 | 128.694 | 0.0 | 0.0 |
| 14 | 163.839 | 0.0 | 0.0 |
| 15 | 145.319 | 0.0 | 0.0 |
| 16 | 147.991 | 0.0 | 0.0 |
| 17 | 213.872 | 0.0 | 0.0 |
| 18 | 220.619 | 0.0 | 0.0 |
| 19 | 170.594 | 0.0 | 0.0 |
| 20 | 207.569 | 0.0 | 0.0 |
| 21 | 764.166 | 0.0 | 1.0 |
| 22 | 246.251 | 0.0 | 0.0 |
| 23 | 122.35 | 0.0 | 0.0 |
| 24 | 121.912 | 0.0 | 0.0 |
| 25 | 117.933 | 0.0 | 0.0 |
| 26 | 149.521 | 0.0 | 0.0 |
| 27 | 94.581 | 0.0 | 0.0 |
| 28 | 162.14 | 0.0 | 0.0 |
| 29 | 123.571 | 0.0 | 0.0 |
| 30 | 95.314 | 0.0 | 0.0 |
| 31 | 92.499 | 0.0 | 0.0 |
| 32 | 82.283 | 0.0 | 0.0 |
| 33 | 92.46 | 0.0 | 0.0 |
| 34 | 85.706 | 0.0 | 0.0 |
| 35 | 113.69 | 0.0 | 0.0 |
| 36 | 90.121 | 0.0 | 0.0 |
| 37 | 85.621 | 0.0 | 0.0 |
| 38 | 97.449 | 0.0 | 0.0 |
| 39 | 89.212 | 0.0 | 0.0 |
| 40 | 89.822 | 0.0 | 0.0 |
| 41 | 94.741 | 0.0 | 0.0 |
| 42 | 98.332 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.3234015 | 0.437236 | 0.47608 |
| atomic-loop | loop | incremental-fec | 0.591103 | 0.81901 | 0.869612 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.0838465 | 0.150211 | 0.312425 |
| apkeep-primitive-loop | loop | incremental-fec | 0.217029 | 0.336693 | 0.438818 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
