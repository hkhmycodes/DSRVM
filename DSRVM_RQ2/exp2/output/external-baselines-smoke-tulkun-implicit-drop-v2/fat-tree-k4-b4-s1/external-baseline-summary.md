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
| tulkun | 1.234740611000234 | 1.2480934160003017 | 221.6484375 |

## Tulkun native update-task metrics

| Primitive event | Median task time (ms) | P95 (ms) |
|---:|---:|---:|
| 1 | 5.667345 | 5.75349 |
| 2 | 1.134973 | 1.218218 |
| 3 | 0.303549 | 0.401516 |
| 4 | 0.406201 | 0.44668 |
| 5 | 0.32309 | 0.364758 |
| 6 | 0.578544 | 0.699804 |
| 7 | 0.247578 | 0.251626 |
| 8 | 0.204135 | 0.205888 |
| 9 | 0.351066 | 0.378874 |
| 10 | 0.216243 | 0.264874 |
| 11 | 13.872164 | 17.037977 |
| 12 | 0.327817 | 0.353037 |
| 13 | 0.162005 | 0.171055 |
| 14 | 0.214587 | 0.23146 |
| 15 | 0.278024 | 0.304876 |
| 16 | 0.385468 | 0.527202 |
| 17 | 0.199377 | 0.270127 |
| 18 | 0.071873 | 0.089665 |
| 19 | 0.102502 | 0.11037 |
| 20 | 0.229254 | 0.261815 |
| 21 | 0.132208 | 0.149166 |
| 22 | 0.079142 | 0.092647 |
| 23 | 0.081476 | 0.108805 |
| 24 | 0.319606 | 0.442691 |
| 25 | 0.131957 | 0.137586 |
| 26 | 0.111726 | 0.122124 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| tulkun-primitive-reach | reach | incremental-safe-set | 0.433174 | 0.705022 | 0.840452 |
| tulkun-primitive-reach | reach | incremental-fec | 0.4301815 | 0.755875 | 0.910524 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
