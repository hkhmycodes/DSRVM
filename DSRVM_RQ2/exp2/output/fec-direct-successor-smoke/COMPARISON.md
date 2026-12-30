# Isolated FEC benchmark comparison

Each row is from an independent Python process. Latencies are averaged across the seed-specific medians; P95/P99 and RSS are averaged across the corresponding seed runs. Structure bytes are averaged across snapshots and seeds.

Expected independent seeds per configuration: 1.

| k | Track | Configuration | Seeds | Update median (ms) | Median change | P95 (ms) | P95 change | P99 (ms) | Peak RSS (MiB) | Structure (KiB) | Structure reduction |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 | loop | cached baseline | 1 | 15.562 | — | 33.395 | — | 34.669 | 99.4 | 626.8 | — |
| 16 | loop | FEC threshold 0.20 | 1 | 10.975 | -29.5% | 25.258 | -24.4% | 25.493 | 99.3 | 296.3 | +52.7% |
| 16 | reach | cached baseline | 1 | 493.456 | — | 1080.207 | — | 1250.575 | 135.1 | 626.8 | — |
| 16 | reach | FEC threshold 0.20 | 1 | 498.899 | +1.1% | 936.549 | -13.3% | 1061.079 | 134.9 | 296.3 | +52.7% |

## Completeness

All configurations contain the expected number of independent seeds.

## Interpretation

- Compare each FEC threshold only with the cached baseline at the same topology and track.
- Fresh-process RSS is configuration-specific and does not inherit retained allocations from a preceding threshold or track.
- FEC structure bytes exclude interpreter/runtime and verification-cache memory.
- A threshold is suitable only when memory reduction and both median and tail latency are acceptable.
