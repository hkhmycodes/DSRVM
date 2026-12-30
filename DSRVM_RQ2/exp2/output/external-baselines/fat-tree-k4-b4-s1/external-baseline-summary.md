# DSRVM external-baseline comparison

- Topology: k=4, seed=1, batch size=4
- Atomic workload SHA-256: 55c253236bfb03d096f9effa0d466715d1afdeb61c93f5a95fde55fe976bf9f4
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
| flash | 0.29389235400049074 | 0.3468145890001324 | 59.625 |
| apkeep | 5.2523258549990715 | 5.702303188001679 | 2363.44921875 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 9.488843 | 10.968399 | 1.897749 | False |
| 2 | impact-restore | 2.613207 | 2.884222 | 1.521722 | False |
| 3 | loop-insert | 35.542687 | 37.789519999999996 | 0.280695 | True |
| 4 | unrelated-update | 1.250204 | 1.41093 | 0.228522 | True |
| 5 | unrelated-restore | 1.209607 | 1.2612999999999999 | 0.223165 | True |
| 6 | loop-remove | 1.819436 | 2.253086 | 1.155823 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 226.467 | 0.0 | 0.0 |
| 2 | 144.913 | 0.0 | 0.0 |
| 3 | 157.109 | 0.0 | 0.0 |
| 4 | 118.595 | 0.0 | 0.0 |
| 5 | 138.193 | 0.0 | 0.0 |
| 6 | 117.403 | 0.0 | 0.0 |
| 7 | 158.116 | 0.0 | 0.0 |
| 8 | 132.176 | 0.0 | 0.0 |
| 9 | 90.365 | 0.0 | 0.0 |
| 10 | 128.946 | 0.0 | 0.0 |
| 11 | 88.365 | 0.0 | 0.0 |
| 12 | 85.28 | 0.0 | 0.0 |
| 13 | 76.06 | 0.0 | 0.0 |
| 14 | 106.399 | 0.0 | 0.0 |
| 15 | 90.231 | 0.0 | 0.0 |
| 16 | 105.968 | 0.0 | 0.0 |
| 17 | 134.909 | 0.0 | 0.0 |
| 18 | 162.497 | 0.0 | 0.0 |
| 19 | 190.013 | 0.0 | 0.0 |
| 20 | 144.917 | 0.0 | 0.0 |
| 21 | 518.36 | 0.0 | 1.0 |
| 22 | 159.238 | 0.0 | 0.0 |
| 23 | 95.122 | 0.0 | 0.0 |
| 24 | 95.582 | 0.0 | 0.0 |
| 25 | 87.591 | 0.0 | 0.0 |
| 26 | 120.054 | 0.0 | 0.0 |
| 27 | 105.685 | 0.0 | 0.0 |
| 28 | 155.141 | 0.0 | 0.0 |
| 29 | 147.283 | 0.0 | 0.0 |
| 30 | 88.147 | 0.0 | 0.0 |
| 31 | 97.415 | 0.0 | 0.0 |
| 32 | 77.671 | 0.0 | 0.0 |
| 33 | 127.032 | 0.0 | 0.0 |
| 34 | 90.659 | 0.0 | 0.0 |
| 35 | 94.075 | 0.0 | 0.0 |
| 36 | 73.928 | 0.0 | 0.0 |
| 37 | 105.346 | 0.0 | 0.0 |
| 38 | 81.67 | 0.0 | 0.0 |
| 39 | 73.546 | 0.0 | 0.0 |
| 40 | 87.042 | 0.0 | 0.0 |
| 41 | 86.5 | 0.0 | 0.0 |
| 42 | 112.158 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.233154 | 0.335203 | 0.350511 |
| atomic-loop | loop | incremental-fec | 0.4563195 | 0.520567 | 0.540812 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.07705200000000001 | 0.15765 | 0.220022 |
| apkeep-primitive-loop | loop | incremental-fec | 0.1692925 | 0.261559 | 0.299437 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
