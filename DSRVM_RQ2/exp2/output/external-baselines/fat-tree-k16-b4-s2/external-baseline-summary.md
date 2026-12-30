# DSRVM external-baseline comparison

- Topology: k=16, seed=2, batch size=4
- Atomic workload SHA-256: 01cf5344f1a9351014df152adf661413d30b3b7901b88ba5e36b49f4b63d0aaf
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
| flash | 3.3413303420002194 | 3.483700325999962 | 357.27734375 |
| apkeep | 10.63039634100096 | 10.826186199999938 | 2603.40234375 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 51.190751 | 88.37324699999999 | 189.477438 | False |
| 2 | impact-restore | 25.180571 | 32.219996 | 352.239501 | False |
| 3 | loop-insert | 86.74766 | 98.233076 | 10.998084 | True |
| 4 | unrelated-update | 12.081377 | 20.747976 | 13.232322 | True |
| 5 | unrelated-restore | 11.111402000000002 | 17.089672999999998 | 8.055826 | True |
| 6 | loop-remove | 15.500825 | 36.654818999999996 | 385.29195 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 329.515 | 0.0 | 0.0 |
| 2 | 106.122 | 0.0 | 0.0 |
| 3 | 210.909 | 0.0 | 0.0 |
| 4 | 92.401 | 0.0 | 0.0 |
| 5 | 183.141 | 0.0 | 0.0 |
| 6 | 71.407 | 0.0 | 0.0 |
| 7 | 160.422 | 0.0 | 0.0 |
| 8 | 99.433 | 0.0 | 0.0 |
| 9 | 157.925 | 0.0 | 0.0 |
| 10 | 168.963 | 0.0 | 0.0 |
| 11 | 110.156 | 0.0 | 0.0 |
| 12 | 108.291 | 0.0 | 0.0 |
| 13 | 116.519 | 0.0 | 0.0 |
| 14 | 104.938 | 0.0 | 0.0 |
| 15 | 101.523 | 0.0 | 0.0 |
| 16 | 93.37 | 0.0 | 0.0 |
| 17 | 148.758 | 0.0 | 0.0 |
| 18 | 89.831 | 0.0 | 0.0 |
| 19 | 132.533 | 0.0 | 0.0 |
| 20 | 101.383 | 0.0 | 0.0 |
| 21 | 682.228 | 0.0 | 1.0 |
| 22 | 232.507 | 0.0 | 0.0 |
| 23 | 162.287 | 0.0 | 0.0 |
| 24 | 172.467 | 0.0 | 0.0 |
| 25 | 109.992 | 0.0 | 0.0 |
| 26 | 179.692 | 0.0 | 0.0 |
| 27 | 122.943 | 0.0 | 0.0 |
| 28 | 104.801 | 0.0 | 0.0 |
| 29 | 90.617 | 0.0 | 0.0 |
| 30 | 81.471 | 0.0 | 0.0 |
| 31 | 183.819 | 0.0 | 0.0 |
| 32 | 81.347 | 0.0 | 0.0 |
| 33 | 148.076 | 0.0 | 0.0 |
| 34 | 89.705 | 0.0 | 0.0 |
| 35 | 98.277 | 0.0 | 0.0 |
| 36 | 62.919 | 0.0 | 0.0 |
| 37 | 169.271 | 0.0 | 0.0 |
| 38 | 71.501 | 0.0 | 0.0 |
| 39 | 75.798 | 0.0 | 0.0 |
| 40 | 203.711 | 0.0 | 0.0 |
| 41 | 70.257 | 0.0 | 0.0 |
| 42 | 65.525 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 3.7072884999999998 | 7.637536 | 7.702979 |
| atomic-loop | loop | incremental-fec | 10.430853500000001 | 22.232798 | 23.051287 |
| apkeep-primitive-loop | loop | incremental-safe-set | 1.107675 | 2.332405 | 3.259688 |
| apkeep-primitive-loop | loop | incremental-fec | 8.331541999999999 | 18.689706 | 21.926792 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
