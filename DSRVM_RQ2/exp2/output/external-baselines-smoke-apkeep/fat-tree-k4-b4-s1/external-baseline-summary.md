# DSRVM external-baseline comparison

- Topology: k=4, seed=1, batch size=4
- Atomic workload SHA-256: 6d07c5fdf3c7530feebbeb60ceadc77a21df140b42bf4ba1bdb6c20399820e29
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

### apkeep
- Status: **scope-limited**

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| apkeep | 6.6871905180000795 | 6.6871905180000795 | 2362.30078125 |

## APKeep affected-update metrics

| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |
|---:|---:|---:|---:|
| 1 | 228.393 | 0.0 | 0.0 |
| 2 | 125.007 | 0.0 | 0.0 |
| 3 | 147.033 | 0.0 | 0.0 |
| 4 | 184.327 | 0.0 | 0.0 |
| 5 | 162.338 | 0.0 | 0.0 |
| 6 | 130.735 | 0.0 | 0.0 |
| 7 | 252.631 | 0.0 | 0.0 |
| 8 | 179.564 | 0.0 | 0.0 |
| 9 | 81.481 | 0.0 | 0.0 |
| 10 | 238.178 | 0.0 | 0.0 |
| 11 | 87.355 | 0.0 | 0.0 |
| 12 | 98.108 | 0.0 | 0.0 |
| 13 | 100.755 | 0.0 | 0.0 |
| 14 | 92.295 | 0.0 | 0.0 |
| 15 | 93.739 | 0.0 | 0.0 |
| 16 | 81.212 | 0.0 | 0.0 |
| 17 | 114.056 | 0.0 | 0.0 |
| 18 | 153.532 | 0.0 | 0.0 |
| 19 | 81.173 | 0.0 | 0.0 |
| 20 | 124.518 | 0.0 | 0.0 |
| 21 | 559.703 | 0.0 | 1.0 |
| 22 | 110.316 | 0.0 | 0.0 |
| 23 | 108.645 | 0.0 | 0.0 |
| 24 | 69.27 | 0.0 | 0.0 |
| 25 | 103.305 | 0.0 | 0.0 |
| 26 | 112.796 | 0.0 | 0.0 |
| 27 | 84.441 | 0.0 | 0.0 |
| 28 | 179.683 | 0.0 | 0.0 |
| 29 | 102.323 | 0.0 | 0.0 |
| 30 | 87.311 | 0.0 | 0.0 |
| 31 | 100.916 | 0.0 | 0.0 |
| 32 | 71.103 | 0.0 | 0.0 |
| 33 | 98.784 | 0.0 | 0.0 |
| 34 | 69.557 | 0.0 | 0.0 |
| 35 | 86.663 | 0.0 | 0.0 |
| 36 | 61.314 | 0.0 | 0.0 |
| 37 | 77.716 | 0.0 | 0.0 |
| 38 | 72.398 | 0.0 | 0.0 |
| 39 | 112.833 | 0.0 | 0.0 |
| 40 | 72.188 | 0.0 | 0.0 |
| 41 | 131.85 | 0.0 | 0.0 |
| 42 | 66.607 | 0.0 | 0.0 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| apkeep-primitive-loop | loop | incremental-safe-set | 0.07299549999999999 | 0.127822 | 0.296279 |
| apkeep-primitive-loop | loop | incremental-fec | 0.17777700000000002 | 0.311913 | 0.381884 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
