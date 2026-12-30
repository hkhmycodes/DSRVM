# DSRVM external-baseline comparison

- Topology: k=4, seed=5, batch size=4
- Atomic workload SHA-256: 815404cd0355d759a88bbb272f5ba80d0ff64ae90ff07844f0bedcd9bf9125a0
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
| flash | 0.3126453299992136 | 0.3673095789999934 | 59.51953125 |
| apkeep | 5.635348929999964 | 5.759406573000888 | 2363.45703125 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 10.863424 | 12.111794 | 2.003893 | False |
| 2 | impact-restore | 2.7931999999999997 | 4.0693459999999995 | 1.623963 | False |
| 3 | loop-insert | 38.068898000000004 | 43.820942 | 0.337839 | True |
| 4 | unrelated-update | 1.567146 | 1.7051180000000001 | 0.284278 | True |
| 5 | unrelated-restore | 1.536499 | 3.735798 | 0.255688 | True |
| 6 | loop-remove | 1.9136799999999998 | 2.1160550000000002 | 1.281861 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 289.305 | 0.0 | 0.0 |
| 2 | 141.546 | 0.0 | 0.0 |
| 3 | 168.835 | 0.0 | 0.0 |
| 4 | 178.032 | 0.0 | 0.0 |
| 5 | 200.45 | 0.0 | 0.0 |
| 6 | 145.515 | 0.0 | 0.0 |
| 7 | 190.698 | 0.0 | 0.0 |
| 8 | 187.257 | 0.0 | 0.0 |
| 9 | 89.656 | 0.0 | 0.0 |
| 10 | 164.44 | 0.0 | 0.0 |
| 11 | 105.879 | 0.0 | 0.0 |
| 12 | 131.97 | 0.0 | 0.0 |
| 13 | 121.158 | 0.0 | 0.0 |
| 14 | 100.537 | 0.0 | 0.0 |
| 15 | 140.546 | 0.0 | 0.0 |
| 16 | 215.812 | 0.0 | 0.0 |
| 17 | 202.912 | 0.0 | 0.0 |
| 18 | 127.682 | 0.0 | 0.0 |
| 19 | 189.249 | 0.0 | 0.0 |
| 20 | 147.022 | 0.0 | 0.0 |
| 21 | 557.181 | 0.0 | 1.0 |
| 22 | 192.112 | 0.0 | 0.0 |
| 23 | 158.227 | 0.0 | 0.0 |
| 24 | 103.516 | 0.0 | 0.0 |
| 25 | 115.922 | 0.0 | 0.0 |
| 26 | 123.23 | 0.0 | 0.0 |
| 27 | 151.315 | 0.0 | 0.0 |
| 28 | 112.088 | 0.0 | 0.0 |
| 29 | 77.364 | 0.0 | 0.0 |
| 30 | 85.684 | 0.0 | 0.0 |
| 31 | 117.828 | 0.0 | 0.0 |
| 32 | 76.907 | 0.0 | 0.0 |
| 33 | 108.663 | 0.0 | 0.0 |
| 34 | 72.665 | 0.0 | 0.0 |
| 35 | 83.684 | 0.0 | 0.0 |
| 36 | 64.887 | 0.0 | 0.0 |
| 37 | 92.886 | 0.0 | 0.0 |
| 38 | 95.893 | 0.0 | 0.0 |
| 39 | 85.418 | 0.0 | 0.0 |
| 40 | 103.996 | 0.0 | 0.0 |
| 41 | 102.37 | 0.0 | 0.0 |
| 42 | 103.54 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.31939249999999997 | 0.694274 | 0.894551 |
| atomic-loop | loop | incremental-fec | 0.5573845 | 0.7081 | 0.874725 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.0805295 | 0.18278 | 0.284659 |
| apkeep-primitive-loop | loop | incremental-fec | 0.1955925 | 0.301413 | 0.41792 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
