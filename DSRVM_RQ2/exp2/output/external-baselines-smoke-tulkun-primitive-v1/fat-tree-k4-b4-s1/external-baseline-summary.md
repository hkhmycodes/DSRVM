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
| tulkun | 1.2922003939993374 | 1.4205573179997373 | 221.97265625 |

## Tulkun native update-task metrics

| Primitive event | Median task time (ms) | P95 (ms) |
|---:|---:|---:|
| 1 | 5.31566 | 5.366901 |
| 2 | 0.14097 | 0.153976 |
| 3 | 1.065015 | 1.100297 |
| 4 | 0.088249 | 0.111539 |
| 5 | 0.336351 | 0.364629 |
| 6 | 0.085887 | 0.090073 |
| 7 | 0.347651 | 0.370967 |
| 8 | 0.03119 | 0.036929 |
| 9 | 0.051678 | 0.054725 |
| 10 | 0.23501 | 0.292104 |
| 11 | 0.037776 | 0.055164 |
| 12 | 0.57501 | 0.642306 |
| 13 | 0.052101 | 0.059343 |
| 14 | 0.215579 | 0.261912 |
| 15 | 0.0591 | 0.059756 |
| 16 | 0.176189 | 0.269774 |
| 17 | 0.351369 | 0.412577 |
| 18 | 0.265946 | 0.319856 |
| 19 | 16.079488 | 20.30741 |
| 20 | 0.369862 | 0.534628 |
| 21 | 0.162141 | 0.163269 |
| 22 | 0.206586 | 0.232188 |
| 23 | 0.027624 | 0.051139 |
| 24 | 0.251593 | 0.299109 |
| 25 | 0.030864 | 0.03192 |
| 26 | 0.359401 | 0.377532 |
| 27 | 0.033967 | 0.044592 |
| 28 | 0.184769 | 0.185117 |
| 29 | 0.029842 | 0.037174 |
| 30 | 0.034758 | 0.034983 |
| 31 | 0.060058 | 0.067141 |
| 32 | 0.032352 | 0.037475 |
| 33 | 0.12907 | 0.131951 |
| 34 | 0.03992 | 0.044081 |
| 35 | 0.19283 | 0.199338 |
| 36 | 0.053929 | 0.072956 |
| 37 | 0.125715 | 0.156905 |
| 38 | 0.087238 | 0.09815 |
| 39 | 0.090111 | 0.0948 |
| 40 | 0.303615 | 0.315998 |
| 41 | 0.145266 | 0.181399 |
| 42 | 0.12917 | 0.132741 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| tulkun-primitive-reach | reach | incremental-safe-set | 0.412903 | 0.647271 | 0.904286 |
| tulkun-primitive-reach | reach | incremental-fec | 0.4371035 | 0.924434 | 1.363889 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
