# DSRVM external-baseline comparison

- Topology: k=4, seed=1, batch size=4
- Atomic workload SHA-256: 55c253236bfb03d096f9effa0d466715d1afdeb61c93f5a95fde55fe976bf9f4
- Warmups / measured repeats: 1 / 3

## Comparability protocol

| Tool | Property | Update unit | Verdict scope |
|---|---|---|---|
| DSRVM | Loop + reachability | Atomic batch or one rule, matching each derived workload | Full per-class; endpoint reachability projected to edge switches |
| Flash | Loop | Atomic multi-rule batch | Native EarlyDetector event detection plus full-snapshot boolean oracle |
| Tulkun | Reachability | One rule; replacement split into delete then insert | Ordered edge-pair queries, destination /24, shortest+2 path bound |
| APKeep | Loop detection | Primitive one-rule events; replace split remove/add | Affected-update loop witnesses, not a full-state snapshot API |

APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun's timing includes its distributed single-machine simulation; it is not treated as a centralized verifier-only latency.

## Correctness checks

### tulkun-vs-dsrvm
- Status: **mismatch**
- Mismatches: 14

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| tulkun | 1.2857878470003925 | 1.4653053989995897 | 226.3515625 |

## Tulkun native update-task metrics

| Primitive event | Median task time (ms) | P95 (ms) |
|---:|---:|---:|
| 1 | 5.65472 | 6.010119 |
| 2 | 1.404256 | 1.51894 |
| 3 | 0.406269 | 0.51966 |
| 4 | 0.355751 | 0.40977 |
| 5 | 0.341951 | 0.352172 |
| 6 | 0.635021 | 0.68442 |
| 7 | 0.249365 | 0.439998 |
| 8 | 0.297664 | 0.319988 |
| 9 | 0.304953 | 0.340417 |
| 10 | 0.241181 | 0.269156 |
| 11 | 8.122953 | 19.79983 |
| 12 | 0.358259 | 0.537392 |
| 13 | 0.123746 | 0.133824 |
| 14 | 0.216497 | 0.23814 |
| 15 | 0.268027 | 0.363002 |
| 16 | 0.314041 | 0.492933 |
| 17 | 0.204618 | 0.235965 |
| 18 | 0.06825 | 0.093228 |
| 19 | 0.086504 | 0.104512 |
| 20 | 0.201373 | 0.233629 |
| 21 | 0.155423 | 0.172395 |
| 22 | 0.112275 | 0.118183 |
| 23 | 0.108288 | 0.109094 |
| 24 | 0.308385 | 0.371563 |
| 25 | 0.151761 | 0.177531 |
| 26 | 0.107951 | 0.152874 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| tulkun-primitive-reach | reach | incremental-safe-set | 0.446054 | 0.723344 | 0.896278 |
| tulkun-primitive-reach | reach | incremental-fec | 0.4260105 | 0.850006 | 1.611376 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
