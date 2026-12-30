# DSRVM external-baseline comparison

- Topology: k=16, seed=4, batch size=4
- Atomic workload SHA-256: 13f44a038057a1393245d2947f1cf4f2ed0f15ce3cf000820f94660dee0bbb83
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
| flash | 3.208527459999459 | 3.322621782001079 | 344.25 |
| apkeep | 11.074338405998787 | 11.190966220001428 | 2606.8828125 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 80.175613 | 86.895938 | 417.060171 | False |
| 2 | impact-restore | 30.558454 | 37.39268 | 351.61795 | False |
| 3 | loop-insert | 85.119429 | 90.425677 | 9.998601 | True |
| 4 | unrelated-update | 11.684202 | 24.062208 | 8.420079 | True |
| 5 | unrelated-restore | 9.827788 | 11.065916999999999 | 7.988669 | True |
| 6 | loop-remove | 14.697593 | 14.748305 | 252.363454 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 340.134 | 0.0 | 0.0 |
| 2 | 86.581 | 0.0 | 0.0 |
| 3 | 218.742 | 0.0 | 0.0 |
| 4 | 64.219 | 0.0 | 0.0 |
| 5 | 194.36 | 0.0 | 0.0 |
| 6 | 95.891 | 0.0 | 0.0 |
| 7 | 241.679 | 0.0 | 0.0 |
| 8 | 110.01 | 0.0 | 0.0 |
| 9 | 163.001 | 0.0 | 0.0 |
| 10 | 172.959 | 0.0 | 0.0 |
| 11 | 127.2 | 0.0 | 0.0 |
| 12 | 120.524 | 0.0 | 0.0 |
| 13 | 96.269 | 0.0 | 0.0 |
| 14 | 97.825 | 0.0 | 0.0 |
| 15 | 101.732 | 0.0 | 0.0 |
| 16 | 97.746 | 0.0 | 0.0 |
| 17 | 129.238 | 0.0 | 0.0 |
| 18 | 91.742 | 0.0 | 0.0 |
| 19 | 140.502 | 0.0 | 0.0 |
| 20 | 95.644 | 0.0 | 0.0 |
| 21 | 635.191 | 0.0 | 1.0 |
| 22 | 214.565 | 0.0 | 0.0 |
| 23 | 147.71 | 0.0 | 0.0 |
| 24 | 141.681 | 0.0 | 0.0 |
| 25 | 83.27 | 0.0 | 0.0 |
| 26 | 148.108 | 0.0 | 0.0 |
| 27 | 116.129 | 0.0 | 0.0 |
| 28 | 87.962 | 0.0 | 0.0 |
| 29 | 77.033 | 0.0 | 0.0 |
| 30 | 72.144 | 0.0 | 0.0 |
| 31 | 224.511 | 0.0 | 0.0 |
| 32 | 82.663 | 0.0 | 0.0 |
| 33 | 98.775 | 0.0 | 0.0 |
| 34 | 93.718 | 0.0 | 0.0 |
| 35 | 128.849 | 0.0 | 0.0 |
| 36 | 62.144 | 0.0 | 0.0 |
| 37 | 101.96 | 0.0 | 0.0 |
| 38 | 71.537 | 0.0 | 0.0 |
| 39 | 59.796 | 0.0 | 0.0 |
| 40 | 64.455 | 0.0 | 0.0 |
| 41 | 72.776 | 0.0 | 0.0 |
| 42 | 65.618 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 3.6143675 | 8.081926 | 8.350607 |
| atomic-loop | loop | incremental-fec | 10.151502 | 23.409499 | 25.971288 |
| apkeep-primitive-loop | loop | incremental-safe-set | 1.0909695 | 2.499716 | 3.099967 |
| apkeep-primitive-loop | loop | incremental-fec | 8.2410265 | 17.968435 | 19.457956 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
