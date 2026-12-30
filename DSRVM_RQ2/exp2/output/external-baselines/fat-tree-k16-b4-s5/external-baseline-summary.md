# DSRVM external-baseline comparison

- Topology: k=16, seed=5, batch size=4
- Atomic workload SHA-256: 36764d580d812a1fd56ea7171bff0d78475a514645f5511381406f06e38246c7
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
| flash | 3.2441849160004494 | 3.43001513100171 | 378.8359375 |
| apkeep | 11.14056223300031 | 13.7611915030011 | 2604.4609375 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 63.807719 | 70.626786 | 277.536154 | False |
| 2 | impact-restore | 21.475430000000003 | 31.788448 | 239.355253 | False |
| 3 | loop-insert | 56.52461 | 85.077647 | 5.856563 | True |
| 4 | unrelated-update | 7.548221000000001 | 9.499214 | 5.56683 | True |
| 5 | unrelated-restore | 7.060301000000001 | 9.951425 | 4.612063 | True |
| 6 | loop-remove | 9.031215 | 12.099129 | 229.394984 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 445.348 | 0.0 | 0.0 |
| 2 | 175.678 | 0.0 | 0.0 |
| 3 | 191.768 | 0.0 | 0.0 |
| 4 | 72.354 | 0.0 | 0.0 |
| 5 | 206.54 | 0.0 | 0.0 |
| 6 | 71.874 | 0.0 | 0.0 |
| 7 | 228.224 | 0.0 | 0.0 |
| 8 | 68.082 | 0.0 | 0.0 |
| 9 | 189.569 | 0.0 | 0.0 |
| 10 | 163.124 | 0.0 | 0.0 |
| 11 | 135.921 | 0.0 | 0.0 |
| 12 | 152.21 | 0.0 | 0.0 |
| 13 | 137.475 | 0.0 | 0.0 |
| 14 | 112.955 | 0.0 | 0.0 |
| 15 | 102.947 | 0.0 | 0.0 |
| 16 | 71.872 | 0.0 | 0.0 |
| 17 | 124.074 | 0.0 | 0.0 |
| 18 | 99.895 | 0.0 | 0.0 |
| 19 | 174.349 | 0.0 | 0.0 |
| 20 | 103.25 | 0.0 | 0.0 |
| 21 | 783.257 | 0.0 | 1.0 |
| 22 | 298.887 | 0.0 | 0.0 |
| 23 | 170.651 | 0.0 | 0.0 |
| 24 | 282.156 | 0.0 | 0.0 |
| 25 | 136.36 | 0.0 | 0.0 |
| 26 | 173.391 | 0.0 | 0.0 |
| 27 | 129.113 | 0.0 | 0.0 |
| 28 | 129.424 | 0.0 | 0.0 |
| 29 | 85.409 | 0.0 | 0.0 |
| 30 | 79.523 | 0.0 | 0.0 |
| 31 | 213.891 | 0.0 | 0.0 |
| 32 | 82.381 | 0.0 | 0.0 |
| 33 | 221.822 | 0.0 | 0.0 |
| 34 | 92.542 | 0.0 | 0.0 |
| 35 | 137.737 | 0.0 | 0.0 |
| 36 | 76.973 | 0.0 | 0.0 |
| 37 | 163.444 | 0.0 | 0.0 |
| 38 | 85.702 | 0.0 | 0.0 |
| 39 | 100.523 | 0.0 | 0.0 |
| 40 | 80.329 | 0.0 | 0.0 |
| 41 | 78.567 | 0.0 | 0.0 |
| 42 | 125.309 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 3.699722 | 3.903806 | 4.104468 |
| atomic-loop | loop | incremental-fec | 10.4562265 | 13.012512 | 15.644456 |
| apkeep-primitive-loop | loop | incremental-safe-set | 1.1833315 | 1.794409 | 2.338772 |
| apkeep-primitive-loop | loop | incremental-fec | 9.0108555 | 12.088827 | 15.415174 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
