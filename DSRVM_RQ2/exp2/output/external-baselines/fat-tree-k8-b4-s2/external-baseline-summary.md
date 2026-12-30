# DSRVM external-baseline comparison

- Topology: k=8, seed=2, batch size=4
- Atomic workload SHA-256: 88612c62880d64006aee6a0f0b79f9c4267e548a3ca65cbef88f52b56a73ee67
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
| flash | 0.6059349950010073 | 0.6742724870000529 | 75.91796875 |
| apkeep | 6.486277633999634 | 8.278011869999318 | 2386.234375 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 18.180366 | 26.825077 | 28.314443 | False |
| 2 | impact-restore | 14.166302 | 15.640120000000001 | 21.328827 | False |
| 3 | loop-insert | 45.212994 | 68.879359 | 3.014282 | True |
| 4 | unrelated-update | 4.259183 | 6.218414 | 2.887194 | True |
| 5 | unrelated-restore | 4.0179 | 4.527163 | 2.838667 | True |
| 6 | loop-remove | 5.403023999999999 | 6.022101 | 14.30987 | False |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 389.038 | 0.0 | 0.0 |
| 2 | 49.069 | 0.0 | 0.0 |
| 3 | 263.161 | 0.0 | 0.0 |
| 4 | 96.02 | 0.0 | 0.0 |
| 5 | 191.36 | 0.0 | 0.0 |
| 6 | 80.192 | 0.0 | 0.0 |
| 7 | 216.569 | 0.0 | 0.0 |
| 8 | 105.837 | 0.0 | 0.0 |
| 9 | 104.244 | 0.0 | 0.0 |
| 10 | 188.815 | 0.0 | 0.0 |
| 11 | 123.83 | 0.0 | 0.0 |
| 12 | 114.346 | 0.0 | 0.0 |
| 13 | 110.11 | 0.0 | 0.0 |
| 14 | 87.862 | 0.0 | 0.0 |
| 15 | 116.078 | 0.0 | 0.0 |
| 16 | 87.895 | 0.0 | 0.0 |
| 17 | 131.97 | 0.0 | 0.0 |
| 18 | 83.84 | 0.0 | 0.0 |
| 19 | 200.353 | 0.0 | 0.0 |
| 20 | 153.354 | 0.0 | 0.0 |
| 21 | 559.15 | 0.0 | 1.0 |
| 22 | 171.557 | 0.0 | 0.0 |
| 23 | 139.162 | 0.0 | 0.0 |
| 24 | 187.539 | 0.0 | 0.0 |
| 25 | 117.051 | 0.0 | 0.0 |
| 26 | 137.66 | 0.0 | 0.0 |
| 27 | 127.221 | 0.0 | 0.0 |
| 28 | 165.763 | 0.0 | 0.0 |
| 29 | 103.503 | 0.0 | 0.0 |
| 30 | 65.184 | 0.0 | 0.0 |
| 31 | 134.238 | 0.0 | 0.0 |
| 32 | 105.156 | 0.0 | 0.0 |
| 33 | 123.921 | 0.0 | 0.0 |
| 34 | 59.428 | 0.0 | 0.0 |
| 35 | 51.936 | 0.0 | 0.0 |
| 36 | 48.868 | 0.0 | 0.0 |
| 37 | 90.183 | 0.0 | 0.0 |
| 38 | 63.111 | 0.0 | 0.0 |
| 39 | 57.705 | 0.0 | 0.0 |
| 40 | 38.413 | 0.0 | 0.0 |
| 41 | 53.863 | 0.0 | 0.0 |
| 42 | 46.206 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.6937979999999999 | 0.832085 | 0.839177 |
| atomic-loop | loop | incremental-fec | 1.480416 | 1.713462 | 2.259222 |
| apkeep-primitive-loop | loop | incremental-safe-set | 0.1970735 | 0.31378 | 0.342207 |
| apkeep-primitive-loop | loop | incremental-fec | 0.8548095 | 1.191612 | 1.419923 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
