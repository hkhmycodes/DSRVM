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

APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun's timing includes its distributed single-machine simulation; it is not treated as a centralized verifier-only latency. The reported Tulkun wall time excludes its non-FIB-mutating final-result sweep, whose duration and raw inclusive wall time are retained separately.

## Correctness checks

### tulkun-vs-dsrvm
- Status: **mismatch**
- Live incremental final-snapshot mismatches: 14 (mismatch)
- Static final-FIB check: **match**
- Static final-FIB mismatches: 0

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| tulkun | 1.292106015999323 | 1.2938452179996023 | 220.40625 |

- Tulkun non-FIB-mutating final-snapshot sweep median: 0.001568208 s (excluded from reported wall time; raw wall time including sweep: 1.292967265999323 s).
- Ingress results (warmup / measured repeats): [56] / [56, 56, 56].
- Strict snapshot output validation complete: True.
- Static snapshot validation error: None.

## Tulkun native update-task metrics

| Primitive event | Median task time (ms) | P95 (ms) |
|---:|---:|---:|
| 1 | 5.765971 | 8.816874 |
| 2 | 1.139645 | 3.97306 |
| 3 | 0.70024 | 0.731166 |
| 4 | 0.37557 | 0.395834 |
| 5 | 0.311989 | 0.427847 |
| 6 | 0.614194 | 0.728245 |
| 7 | 0.270634 | 0.511343 |
| 8 | 0.280546 | 0.803116 |
| 9 | 0.324496 | 0.355526 |
| 10 | 0.219759 | 0.269829 |
| 11 | 17.828833 | 24.192913 |
| 12 | 0.345372 | 0.999961 |
| 13 | 0.124086 | 0.257481 |
| 14 | 0.224961 | 0.264039 |
| 15 | 0.291713 | 0.956631 |
| 16 | 0.390209 | 1.215579 |
| 17 | 0.189006 | 0.199047 |
| 18 | 0.081864 | 0.084607 |
| 19 | 0.151848 | 0.159863 |
| 20 | 0.421635 | 0.709932 |
| 21 | 0.147493 | 0.149398 |
| 22 | 0.088998 | 0.091861 |
| 23 | 0.085369 | 0.431697 |
| 24 | 0.303193 | 2.132534 |
| 25 | 0.143242 | 0.15083 |
| 26 | 0.11791 | 0.62812 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| tulkun-primitive-reach | reach | incremental-safe-set | 0.4472125 | 0.710232 | 0.843569 |
| tulkun-primitive-reach | reach | incremental-fec | 0.409856 | 0.789906 | 0.874929 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
