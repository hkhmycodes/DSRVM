# DSRVM external-baseline comparison

- Topology: k=8, seed=1, batch size=4
- Atomic workload SHA-256: 8619f59c37dbeb89e929c15b962acee465d934b614ef77f833b1c72676fd1c4b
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
| flash | 0.6264794180005993 | 0.6810058289993322 | 75.22265625 |
| apkeep | 6.430583413000932 | 7.316490851999333 | 2385.26953125 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 17.984892 | 21.204208 | 29.697627 | False |
| 2 | impact-restore | 14.438296 | 16.394227 | 23.542605 | False |
| 3 | loop-insert | 50.041366000000004 | 59.571021 | 2.986012 | True |
| 4 | unrelated-update | 4.735561 | 5.771549 | 2.943886 | True |
| 5 | unrelated-restore | 4.733392 | 5.564184 | 2.860871 | True |
| 6 | loop-remove | 5.407654 | 6.126393 | 15.706891 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 398.612 | 0.0 | 0.0 |
| 2 | 142.619 | 0.0 | 0.0 |
| 3 | 181.268 | 0.0 | 0.0 |
| 4 | 111.699 | 0.0 | 0.0 |
| 5 | 145.301 | 0.0 | 0.0 |
| 6 | 82.438 | 0.0 | 0.0 |
| 7 | 181.02 | 0.0 | 0.0 |
| 8 | 90.621 | 0.0 | 0.0 |
| 9 | 104.728 | 0.0 | 0.0 |
| 10 | 160.854 | 0.0 | 0.0 |
| 11 | 66.661 | 0.0 | 0.0 |
| 12 | 65.84 | 0.0 | 0.0 |
| 13 | 97.669 | 0.0 | 0.0 |
| 14 | 64.031 | 0.0 | 0.0 |
| 15 | 90.485 | 0.0 | 0.0 |
| 16 | 102.037 | 0.0 | 0.0 |
| 17 | 145.29 | 0.0 | 0.0 |
| 18 | 101.499 | 0.0 | 0.0 |
| 19 | 138.736 | 0.0 | 0.0 |
| 20 | 92.578 | 0.0 | 0.0 |
| 21 | 605.645 | 0.0 | 1.0 |
| 22 | 219.327 | 0.0 | 0.0 |
| 23 | 144.609 | 0.0 | 0.0 |
| 24 | 157.51 | 0.0 | 0.0 |
| 25 | 133.887 | 0.0 | 0.0 |
| 26 | 130.332 | 0.0 | 0.0 |
| 27 | 118.893 | 0.0 | 0.0 |
| 28 | 107.993 | 0.0 | 0.0 |
| 29 | 80.228 | 0.0 | 0.0 |
| 30 | 72.565 | 0.0 | 0.0 |
| 31 | 105.635 | 0.0 | 0.0 |
| 32 | 78.787 | 0.0 | 0.0 |
| 33 | 108.25 | 0.0 | 0.0 |
| 34 | 71.39 | 0.0 | 0.0 |
| 35 | 59.517 | 0.0 | 0.0 |
| 36 | 57.398 | 0.0 | 0.0 |
| 37 | 68.027 | 0.0 | 0.0 |
| 38 | 64.513 | 0.0 | 0.0 |
| 39 | 52.378 | 0.0 | 0.0 |
| 40 | 60.1 | 0.0 | 0.0 |
| 41 | 59.819 | 0.0 | 0.0 |
| 42 | 56.393 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.7046669999999999 | 0.808601 | 0.917433 |
| atomic-loop | loop | incremental-fec | 1.470594 | 1.610305 | 1.687608 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.211931 | 0.352163 | 0.448214 |
| apkeep-primitive-loop | loop | incremental-fec | 0.883667 | 1.250868 | 1.911722 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
