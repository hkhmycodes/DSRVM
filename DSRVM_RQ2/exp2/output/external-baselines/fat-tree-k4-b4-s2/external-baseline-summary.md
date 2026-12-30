# DSRVM external-baseline comparison

- Topology: k=4, seed=2, batch size=4
- Atomic workload SHA-256: d3ed197f0fa3e98bfa6c2cbd20025c6dd459ee347602b02407d1bde437258553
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
| flash | 0.3338023129999783 | 0.3935668670001178 | 59.7734375 |
| apkeep | 6.262531169000795 | 6.511584972000492 | 2361.84375 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 10.707404 | 13.669402 | 2.207161 | False |
| 2 | impact-restore | 3.255358 | 3.89565 | 1.631187 | False |
| 3 | loop-insert | 47.951345 | 49.904036000000005 | 0.326708 | True |
| 4 | unrelated-update | 1.468489 | 2.462818 | 0.313423 | True |
| 5 | unrelated-restore | 1.478578 | 2.234048 | 0.278696 | True |
| 6 | loop-remove | 2.059041 | 2.769537 | 1.52463 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 338.261 | 0.0 | 0.0 |
| 2 | 103.738 | 0.0 | 0.0 |
| 3 | 196.472 | 0.0 | 0.0 |
| 4 | 132.362 | 0.0 | 0.0 |
| 5 | 202.259 | 0.0 | 0.0 |
| 6 | 145.232 | 0.0 | 0.0 |
| 7 | 195.263 | 0.0 | 0.0 |
| 8 | 124.232 | 0.0 | 0.0 |
| 9 | 92.502 | 0.0 | 0.0 |
| 10 | 183.663 | 0.0 | 0.0 |
| 11 | 123.868 | 0.0 | 0.0 |
| 12 | 141.754 | 0.0 | 0.0 |
| 13 | 126.105 | 0.0 | 0.0 |
| 14 | 170.852 | 0.0 | 0.0 |
| 15 | 124.993 | 0.0 | 0.0 |
| 16 | 169.835 | 0.0 | 0.0 |
| 17 | 123.715 | 0.0 | 0.0 |
| 18 | 134.059 | 0.0 | 0.0 |
| 19 | 148.158 | 0.0 | 0.0 |
| 20 | 179.462 | 0.0 | 0.0 |
| 21 | 579.168 | 0.0 | 1.0 |
| 22 | 177.218 | 0.0 | 0.0 |
| 23 | 136.731 | 0.0 | 0.0 |
| 24 | 173.699 | 0.0 | 0.0 |
| 25 | 149.055 | 0.0 | 0.0 |
| 26 | 100.224 | 0.0 | 0.0 |
| 27 | 99.187 | 0.0 | 0.0 |
| 28 | 113.36 | 0.0 | 0.0 |
| 29 | 77.619 | 0.0 | 0.0 |
| 30 | 90.13 | 0.0 | 0.0 |
| 31 | 111.909 | 0.0 | 0.0 |
| 32 | 95.287 | 0.0 | 0.0 |
| 33 | 144.292 | 0.0 | 0.0 |
| 34 | 101.724 | 0.0 | 0.0 |
| 35 | 114.817 | 0.0 | 0.0 |
| 36 | 106.912 | 0.0 | 0.0 |
| 37 | 119.8 | 0.0 | 0.0 |
| 38 | 103.091 | 0.0 | 0.0 |
| 39 | 93.166 | 0.0 | 0.0 |
| 40 | 100.057 | 0.0 | 0.0 |
| 41 | 121.259 | 0.0 | 0.0 |
| 42 | 151.745 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.27237 | 0.377572 | 0.417664 |
| atomic-loop | loop | incremental-fec | 0.5314635 | 0.582061 | 0.654539 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.07274800000000001 | 0.108258 | 0.152048 |
| apkeep-primitive-loop | loop | incremental-fec | 0.200608 | 0.299104 | 0.349986 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
