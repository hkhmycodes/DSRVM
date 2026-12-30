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

APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun's timing includes its distributed single-machine simulation; it is not treated as a centralized verifier-only latency. The reported Tulkun wall time excludes its read-only final-result sweep, whose duration and raw inclusive wall time are retained separately.

## Correctness checks

### tulkun-vs-dsrvm
- Status: **mismatch**
- Live incremental final-snapshot mismatches: 3 (mismatch)
- Static final-FIB check: **match**
- Static final-FIB mismatches: 0

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| tulkun | 1.6152367610001677 | 1.751136046000801 | 222.0546875 |

- Tulkun read-only final-snapshot sweep median: 0.042982291 s (excluded from reported wall time; raw wall time including sweep: 1.6599649680001676 s).

## Tulkun native update-task metrics

| Primitive event | Median task time (ms) | P95 (ms) |
|---:|---:|---:|
| 1 | 7.141048 | 8.304582 |
| 2 | 1.598291 | 1.77404 |
| 3 | 0.582883 | 0.796321 |
| 4 | 0.466198 | 0.48958 |
| 5 | 0.343798 | 0.350375 |
| 6 | 0.953982 | 1.116072 |
| 7 | 0.374269 | 0.38214 |
| 8 | 0.279529 | 0.703292 |
| 9 | 0.604194 | 0.619006 |
| 10 | 0.383247 | 0.470736 |
| 11 | 23.129893 | 29.022993 |
| 12 | 0.403636 | 0.509108 |
| 13 | 0.167199 | 0.174931 |
| 14 | 0.268383 | 0.404003 |
| 15 | 0.455946 | 0.536159 |
| 16 | 0.58491 | 1.219382 |
| 17 | 0.222922 | 0.56068 |
| 18 | 0.119715 | 0.135214 |
| 19 | 0.134924 | 0.169616 |
| 20 | 0.336213 | 0.363363 |
| 21 | 0.187713 | 0.195419 |
| 22 | 0.118707 | 0.122379 |
| 23 | 0.071699 | 0.135819 |
| 24 | 0.331392 | 0.36491 |
| 25 | 0.153738 | 0.15651 |
| 26 | 0.134815 | 0.148649 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| tulkun-primitive-reach | reach | incremental-safe-set | 0.4624545 | 0.72872 | 1.330127 |
| tulkun-primitive-reach | reach | incremental-fec | 0.447615 | 0.821831 | 5.304625 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
