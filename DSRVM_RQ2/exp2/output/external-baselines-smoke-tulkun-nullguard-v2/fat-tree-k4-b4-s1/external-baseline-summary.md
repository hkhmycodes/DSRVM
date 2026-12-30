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

### tulkun-vs-dsrvm
- Status: **mismatch**
- Mismatches: 8

## External runtime and memory

| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |
|---|---:|---:|---:|
| tulkun | 1.2002497019998373 | 1.2047792280000067 | 218.0546875 |

## Tulkun native update-task metrics

| Rule event | Median task time (ms) | P95 (ms) |
|---:|---:|---:|
| 1 | 5.415739 | 5.71238 |
| 2 | 1.086618 | 1.103558 |
| 3 | 0.311781 | 0.333293 |
| 4 | 0.345193 | 0.455923 |
| 5 | 0.003557 | 0.005296 |
| 6 | 0.003936 | 0.006785 |
| 7 | 0.002797 | 0.003035 |
| 8 | 0.002726 | 0.008283 |
| 9 | 0.329796 | 0.398011 |
| 10 | 17.733855 | 27.577496 |
| 11 | 0.161093 | 0.273646 |
| 12 | 0.301834 | 0.320781 |
| 13 | 0.287266 | 0.386914 |
| 14 | 0.406435 | 0.421385 |
| 15 | 0.244811 | 0.251635 |
| 16 | 0.003169 | 0.004222 |
| 17 | 0.002631 | 0.003088 |
| 18 | 0.002626 | 0.002871 |
| 19 | 0.001904 | 0.003228 |
| 20 | 0.117056 | 0.125482 |
| 21 | 0.00284 | 0.003617 |
| 22 | 0.002516 | 0.003103 |

## DSRVM update-to-verdict

| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---:|---:|---:|
| per-rule-reach | reach | incremental-safe-set | 0.449934 | 0.769197 | 0.88191 |
| per-rule-reach | reach | incremental-fec | 0.451881 | 0.866675 | 1.004127 |

## Interpretation guardrails

- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.
- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.
- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.
- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.
- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.
- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.
