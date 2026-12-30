# DSRVM external-baseline comparison

- Topology: k=4, seed=1, batch size=4
- Atomic workload SHA-256: 55c253236bfb03d096f9effa0d466715d1afdeb61c93f5a95fde55fe976bf9f4
- Warmups / measured repeats: 1 / 3

## Comparability protocol

| Tool | Property | Update unit | Verdict scope |
|---|---|---|---|
| DSRVM | Loop + reachability | Atomic batch or one rule, matching each derived workload | Full per-class; endpoint reachability projected to edge switches |
| Flash | Loop | Atomic multi-rule batch | Native EarlyDetector event detection plus full-snapshot boolean oracle |
| Tulkun | Reachability | One rule; native modify for replacement | Ordered edge-pair queries, destination /24, shortest+2 path bound |
| APKeep | Loop detection | Primitive one-rule events; replace split remove/add | Affected-update loop witnesses, not a full-state snapshot API |

APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun's timing includes its distributed single-machine simulation; it is not treated as a centralized verifier-only latency.

## Correctness checks

### apkeep
- Status: **scope-limited**

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| apkeep | 4.993898646999924 | 5.359928920000129 | 2366.796875 |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 238.946 | 0.0 | 0.0 |
| 2 | 134.182 | 0.0 | 0.0 |
| 3 | 176.209 | 0.0 | 0.0 |
| 4 | 145.853 | 0.0 | 0.0 |
| 5 | 159.79 | 0.0 | 0.0 |
| 6 | 116.39 | 0.0 | 0.0 |
| 7 | 142.68 | 0.0 | 0.0 |
| 8 | 106.697 | 0.0 | 0.0 |
| 9 | 73.581 | 0.0 | 0.0 |
| 10 | 225.176 | 0.0 | 0.0 |
| 11 | 70.999 | 0.0 | 0.0 |
| 12 | 75.578 | 0.0 | 0.0 |
| 13 | 100.027 | 0.0 | 0.0 |
| 14 | 99.058 | 0.0 | 0.0 |
| 15 | 83.084 | 0.0 | 0.0 |
| 16 | 69.538 | 0.0 | 0.0 |
| 17 | 94.776 | 0.0 | 0.0 |
| 18 | 151.313 | 0.0 | 0.0 |
| 19 | 121.611 | 0.0 | 0.0 |
| 20 | 116.033 | 0.0 | 0.0 |
| 21 | 513.01 | 0.0 | 1.0 |
| 22 | 140.52 | 0.0 | 0.0 |
| 23 | 98.803 | 0.0 | 0.0 |
| 24 | 85.723 | 0.0 | 0.0 |
| 25 | 86.594 | 0.0 | 0.0 |
| 26 | 94.745 | 0.0 | 0.0 |
| 27 | 113.026 | 0.0 | 0.0 |
| 28 | 148.636 | 0.0 | 0.0 |
| 29 | 98.859 | 0.0 | 0.0 |
| 30 | 74.752 | 0.0 | 0.0 |
| 31 | 109.584 | 0.0 | 0.0 |
| 32 | 63.021 | 0.0 | 0.0 |
| 33 | 123.83 | 0.0 | 0.0 |
| 34 | 87.181 | 0.0 | 0.0 |
| 35 | 112.398 | 0.0 | 0.0 |
| 36 | 106.278 | 0.0 | 0.0 |
| 37 | 98.666 | 0.0 | 0.0 |
| 38 | 81.011 | 0.0 | 0.0 |
| 39 | 112.035 | 0.0 | 0.0 |
| 40 | 78.839 | 0.0 | 0.0 |
| 41 | 76.366 | 0.0 | 0.0 |
| 42 | 114.897 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| apkeep-primitive-loop | loop | incremental-safe-set | 0.0725285 | 0.136246 | 0.223697 |
| apkeep-primitive-loop | loop | incremental-fec | 0.1712665 | 0.27912 | 0.704626 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
