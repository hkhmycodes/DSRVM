# External-baseline comparison report

Configurations audited: **15** (3 topology sizes × 5 seeds).
Expected baseline pins: Flash b22993080047daaa3ab8cf8b21ad665b5a10dc86; APKeep 7b71bff46f247ca623d39ccab65c03c0ec01cb6b.

## Atomic update timing

Median / P95 in milliseconds. Flash is maintenance plus native EarlyDetector time; DSRVM is update-to-verdict. Flash full-snapshot oracle time is separate.

| Topology | Safe-set median / P95 | FEC median / P95 | Flash median / P95 |
| --- | --- | --- | --- |
| k=4 (20 switches) | 0.278 / 0.458 | 0.512 / 0.689 | 2.735 / 47.014 |
| k=8 (80 switches) | 0.686 / 0.794 | 1.441 / 3.091 | 9.453 / 47.633 |
| k=16 (320 switches) | 3.700 / 7.898 | 10.270 / 22.247 | 16.951 / 85.119 |

## Primitive update timing

Median / P95 in milliseconds. APKeep is update-only; its property-check time is separate and reported in whole milliseconds. DSRVM includes update-to-verdict. These values are not a like-for-like end-to-end ranking.

| Topology | Safe-set median / P95 | FEC median / P95 | APKeep median / P95 | APKeep property median ms |
| --- | --- | --- | --- | --- |
| k=4 | 0.080 / 0.145 | 0.199 / 0.315 | 0.124 / 0.311 | 0 |
| k=8 | 0.200 / 0.318 | 0.856 / 1.325 | 0.103 / 0.306 | 0 |
| k=16 | 1.106 / 2.238 | 8.436 / 18.146 | 0.116 / 0.362 | 0 |

## Peak process-tree RSS

Median MiB. RSS includes runtime and wrapper processes. APKeep is launched through script around the JVM; summing parent and child RSS may count shared pages more than once. Validate with PSS before drawing physical-memory conclusions.

| Topology | Safe-set MiB | FEC MiB | Flash MiB | APKeep MiB |
| --- | --- | --- | --- | --- |
| k=4 | 17.527 | 17.949 | 59.625 | 2363.336 |
| k=8 | 23.680 | 24.113 | 75.648 | 2385.379 |
| k=16 | 114.992 | 115.492 | 368.895 | 2603.402 |

## FEC representation

Median post-update structural estimates in bytes; these are not total process RSS.

| Topology | Mask bytes | Fallback bytes | Successor index bytes | Total bytes | Packed groups | Fallback devices |
| --- | --- | --- | --- | --- | --- | --- |
| k=4 | 0 | 5338 | 3888 | 9226 | 0 | 20 |
| k=8 | 0 | 23762 | 20784 | 44546 | 0 | 80 |
| k=16 | 4360 | 83584 | 184640 | 303360 | 256 | 192 |

## Experimental fairness and interpretation

- DSRVM is Python; Flash and APKeep are Java. Results characterize these implementations and runtimes, not language-independent algorithm complexity.
- DSRVM warm-up and measured repetitions share a Python process. The external runner launches a fresh JVM for warm-up and each measured repetition, so Java JIT state is not retained from warm-up into measurement.
- RSS includes interpreter/JVM and wrapper overhead; it is not algorithm-only memory.
- APKeep average update time excludes its property-check time. Integer-millisecond property timing has insufficient resolution for many short events. APKeep exposes affected-update witnesses, not a complete current-state loop snapshot API.
- Flash full-snapshot boolean is the correctness oracle. EarlyDetector latency is separate; do not add full-snapshot time to Flash native latency.
- Flash diagnostics: 75 measured Flash stdout logs contain DEBUG_CYCLE output; rerun with flash.debugCycle disabled before accepting Flash timing.
- Flash early-detector/full-snapshot disagreements detected: 0.
- Five seeds and five measured repetitions are reported using medians and tail percentiles; medians alone do not establish statistical significance.

## Generated files

- engine_comparison.csv, event_timing.csv, matrix_audit.csv, fec_representation.csv
- engine_comparison.tex, primitive_timing.tex, memory_comparison.tex
- atomic_latency.svg, primitive_timing.svg, memory_rss_all.svg, memory_rss_without_apkeep.svg
- fec_representation.svg, event_latency.svg, measurement_methodology.svg, summary.json

The current matrix is preliminary performance evidence until the Java warm-up process model is made symmetric and Flash diagnostic output is disabled.
