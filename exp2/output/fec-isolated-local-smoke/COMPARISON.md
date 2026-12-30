# Isolated FEC benchmark comparison

Each row is from an independent Python process. Latencies are averaged across the seed-specific medians; P95/P99 and RSS are averaged across the corresponding seed runs. Structure bytes are averaged across snapshots and seeds.

Expected independent seeds per configuration: 1.

| k | Track | Configuration | Seeds | Update median (ms) | Median change | P95 (ms) | P95 change | P99 (ms) | Peak RSS (MiB) | Structure (KiB) | Structure reduction |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | loop | cached baseline | 1 | 0.617 | — | 0.676 | — | 0.676 | 17.6 | 16.9 | — |
| 4 | loop | FEC threshold 0.20 | 1 | 0.740 | +20.1% | 0.930 | +37.5% | 0.930 | 17.7 | 8.6 | +49.2% |
| 4 | reach | cached baseline | 1 | 0.865 | — | 1.117 | — | 1.117 | 17.6 | 16.9 | — |
| 4 | reach | FEC threshold 0.20 | 1 | 1.220 | +41.1% | 1.304 | +16.8% | 1.304 | 17.6 | 8.6 | +49.2% |

## Completeness

All configurations contain the expected number of independent seeds.

## Interpretation

- Compare each FEC threshold only with the cached baseline at the same topology and track.
- Fresh-process RSS is configuration-specific and does not inherit retained allocations from a preceding threshold or track.
- FEC structure bytes exclude interpreter/runtime and verification-cache memory.
- A threshold is suitable only when memory reduction and both median and tail latency are acceptable.
