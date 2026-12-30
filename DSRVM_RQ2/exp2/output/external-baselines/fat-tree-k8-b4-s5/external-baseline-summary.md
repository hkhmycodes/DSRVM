# DSRVM external-baseline comparison

- Topology: k=8, seed=5, batch size=4
- Atomic workload SHA-256: 6811d74ab13b61560071ff9c0074d822f4426b1ef11a1f969276532e4c39e8cf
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
| flash | 0.5695206740001595 | 0.7174706729983882 | 75.421875 |
| apkeep | 5.817933252999865 | 5.902791909000371 | 2386.15625 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 15.679383999999999 | 17.873213 | 25.602971 | False |
| 2 | impact-restore | 11.923987 | 12.547521 | 19.546974 | False |
| 3 | loop-insert | 42.553062999999995 | 46.363216 | 2.696643 | True |
| 4 | unrelated-update | 4.675931 | 4.8794900000000005 | 2.570889 | True |
| 5 | unrelated-restore | 4.374936 | 4.635113 | 2.580129 | True |
| 6 | loop-remove | 4.915341 | 5.344739000000001 | 14.855008 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 367.1 | 0.0 | 0.0 |
| 2 | 92.215 | 0.0 | 0.0 |
| 3 | 181.299 | 0.0 | 0.0 |
| 4 | 125.793 | 0.0 | 0.0 |
| 5 | 170.246 | 0.0 | 0.0 |
| 6 | 69.351 | 0.0 | 0.0 |
| 7 | 216.462 | 0.0 | 0.0 |
| 8 | 104.202 | 0.0 | 0.0 |
| 9 | 106.117 | 0.0 | 0.0 |
| 10 | 164.72 | 0.0 | 0.0 |
| 11 | 78.261 | 0.0 | 0.0 |
| 12 | 100.008 | 0.0 | 0.0 |
| 13 | 95.417 | 0.0 | 0.0 |
| 14 | 66.239 | 0.0 | 0.0 |
| 15 | 88.575 | 0.0 | 0.0 |
| 16 | 74.47 | 0.0 | 0.0 |
| 17 | 141.279 | 0.0 | 0.0 |
| 18 | 78.009 | 0.0 | 0.0 |
| 19 | 137.194 | 0.0 | 0.0 |
| 20 | 96.321 | 0.0 | 0.0 |
| 21 | 604.405 | 0.0 | 1.0 |
| 22 | 160.323 | 0.0 | 0.0 |
| 23 | 135.928 | 0.0 | 0.0 |
| 24 | 143.115 | 0.0 | 0.0 |
| 25 | 113.527 | 0.0 | 0.0 |
| 26 | 127.727 | 0.0 | 0.0 |
| 27 | 86.338 | 0.0 | 0.0 |
| 28 | 115.948 | 0.0 | 0.0 |
| 29 | 89.101 | 0.0 | 0.0 |
| 30 | 56.48 | 0.0 | 0.0 |
| 31 | 140.226 | 0.0 | 0.0 |
| 32 | 99.872 | 0.0 | 0.0 |
| 33 | 113.772 | 0.0 | 0.0 |
| 34 | 56.865 | 0.0 | 0.0 |
| 35 | 51.069 | 0.0 | 0.0 |
| 36 | 52.187 | 0.0 | 0.0 |
| 37 | 82.608 | 0.0 | 0.0 |
| 38 | 55.064 | 0.0 | 0.0 |
| 39 | 49.381 | 0.0 | 0.0 |
| 40 | 36.169 | 0.0 | 0.0 |
| 41 | 55.53 | 0.0 | 0.0 |
| 42 | 42.276 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.6760660000000001 | 0.750033 | 0.786051 |
| atomic-loop | loop | incremental-fec | 2.833652 | 3.32575 | 3.522074 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.197191 | 0.313997 | 0.358839 |
| apkeep-primitive-loop | loop | incremental-fec | 0.8128885 | 1.15324 | 1.673636 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
