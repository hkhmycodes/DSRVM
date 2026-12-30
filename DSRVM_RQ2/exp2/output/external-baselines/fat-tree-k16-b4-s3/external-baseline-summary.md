# DSRVM external-baseline comparison

- Topology: k=16, seed=3, batch size=4
- Atomic workload SHA-256: 3d18eebb29e6b96a2200c62043c5b4c775660a4ba2b95e45a7660de09e3e7562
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
| flash | 3.150242220999644 | 3.2419977200006542 | 395.91015625 |
| apkeep | 10.442237535000459 | 10.629942433000906 | 2605.515625 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 62.352515000000004 | 82.332198 | 205.992759 | False |
| 2 | impact-restore | 16.235975 | 21.504707 | 188.732535 | False |
| 3 | loop-insert | 46.86371 | 49.999091 | 6.418709 | True |
| 4 | unrelated-update | 7.495352 | 10.665733 | 4.775556 | True |
| 5 | unrelated-restore | 6.883746 | 7.040483 | 3.980311 | True |
| 6 | loop-remove | 7.04721 | 7.679266999999999 | 180.402304 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 372.929 | 0.0 | 0.0 |
| 2 | 109.863 | 0.0 | 0.0 |
| 3 | 188.564 | 0.0 | 0.0 |
| 4 | 77.273 | 0.0 | 0.0 |
| 5 | 179.483 | 0.0 | 0.0 |
| 6 | 65.662 | 0.0 | 0.0 |
| 7 | 203.341 | 0.0 | 0.0 |
| 8 | 93.046 | 0.0 | 0.0 |
| 9 | 145.968 | 0.0 | 0.0 |
| 10 | 177.941 | 0.0 | 0.0 |
| 11 | 104.653 | 0.0 | 0.0 |
| 12 | 85.56 | 0.0 | 0.0 |
| 13 | 104.78 | 0.0 | 0.0 |
| 14 | 80.625 | 0.0 | 0.0 |
| 15 | 85.685 | 0.0 | 0.0 |
| 16 | 87.978 | 0.0 | 0.0 |
| 17 | 129.484 | 0.0 | 0.0 |
| 18 | 79.007 | 0.0 | 0.0 |
| 19 | 118.436 | 0.0 | 0.0 |
| 20 | 100.115 | 0.0 | 0.0 |
| 21 | 686.495 | 0.0 | 1.0 |
| 22 | 204.787 | 0.0 | 0.0 |
| 23 | 161.686 | 0.0 | 0.0 |
| 24 | 167.123 | 0.0 | 0.0 |
| 25 | 105.332 | 0.0 | 0.0 |
| 26 | 118.408 | 0.0 | 0.0 |
| 27 | 95.436 | 0.0 | 0.0 |
| 28 | 137.923 | 0.0 | 0.0 |
| 29 | 80.358 | 0.0 | 0.0 |
| 30 | 70.773 | 0.0 | 0.0 |
| 31 | 225.325 | 0.0 | 0.0 |
| 32 | 123.279 | 0.0 | 0.0 |
| 33 | 194.297 | 0.0 | 0.0 |
| 34 | 94.911 | 0.0 | 0.0 |
| 35 | 190.535 | 0.0 | 0.0 |
| 36 | 59.956 | 0.0 | 0.0 |
| 37 | 77.246 | 0.0 | 0.0 |
| 38 | 74.422 | 0.0 | 0.0 |
| 39 | 61.606 | 0.0 | 0.0 |
| 40 | 50.515 | 0.0 | 0.0 |
| 41 | 71.332 | 0.0 | 0.0 |
| 42 | 54.042 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 7.2056575 | 8.063621 | 8.142383 |
| atomic-loop | loop | incremental-fec | 10.187630500000001 | 22.406885 | 24.122705 |
| apkeep-primitive-loop | loop | incremental-safe-set | 1.0672730000000001 | 2.246202 | 3.180166 |
| apkeep-primitive-loop | loop | incremental-fec | 8.1890535 | 18.455058 | 19.802479 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
