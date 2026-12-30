# DSRVM external-baseline comparison

- Topology: k=4, seed=1, batch size=4
- Atomic workload SHA-256: 55c253236bfb03d096f9effa0d466715d1afdeb61c93f5a95fde55fe976bf9f4
- Warmups / measured repeats: 0 / 1

## Comparability protocol

| Tool | Property | Update unit | Verdict scope |
|---|---|---|---|
| DSRVM | Loop + reachability | Atomic batch or one rule, matching each derived workload | Full per-class; endpoint reachability projected to edge switches |
| Flash | Loop | Atomic multi-rule batch | Native EarlyDetector event detection plus full-snapshot boolean oracle |
| Tulkun | Reachability | One rule; native modify for replacement | Ordered edge-pair queries, destination /24, shortest+2 path bound |
| APKeep | Loop detection | Primitive one-rule events; replace split remove/add | Affected-update loop witnesses, not a full-state snapshot API |

APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun's timing includes its distributed single-machine simulation; it is not treated as a centralized verifier-only latency.

## Correctness checks

### flash-vs-dsrvm
- {"incremental-fec": {"compared_property": "boolean loop presence", "mismatches": [{"dsrvm": true, "flash": false, "snapshot": 3}, {"dsrvm": true, "flash": false, "snapshot": 4}, {"dsrvm": true, "flash": false, "snapshot": 5}], "snapshot_count": 7, "status": "mismatch"}, "incremental-safe-set": {"compared_property": "boolean loop presence", "mismatches": [{"dsrvm": true, "flash": false, "snapshot": 3}, {"dsrvm": true, "flash": false, "snapshot": 4}, {"dsrvm": true, "flash": false, "snapshot": 5}], "snapshot_count": 7, "status": "mismatch"}}

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| flash | 0.24956466799994814 | 0.24956466799994814 | 58.6484375 |

## Flash native EarlyDetector event metrics

| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |
|---:|---|---:|---:|---:|---|
| 1 | impact-drop | 9.042841 | 9.042841 | 1.59132 | False |
| 2 | impact-restore | 2.590651 | 2.590651 | 1.330751 | False |
| 3 | loop-insert | 3.959511 | 3.959511 | 1.365966 | False |
| 4 | unrelated-update | 1.856409 | 1.856409 | 1.233738 | False |
| 5 | unrelated-restore | 1.9428910000000001 | 1.9428910000000001 | 1.393673 | False |
| 6 | loop-remove | 1.551783 | 1.551783 | 1.228861 | False |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| atomic-loop | loop | incremental-safe-set | 0.2899695 | 0.392188 | 0.392188 |
| atomic-loop | loop | incremental-fec | 0.492238 | 0.602808 | 0.602808 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
