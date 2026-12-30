# Isolated FEC benchmark comparison

Each row is from an independent Python process. Latencies are averaged across the seed-specific medians; P95/P99 and RSS are averaged across the corresponding seed runs. Structure bytes are averaged across snapshots and seeds.

Expected independent seeds per configuration: 5.

| k | Track | Configuration | Seeds | Update median (ms) | Median change | P95 (ms) | P95 change | P99 (ms) | Peak RSS (MiB) | Structure (KiB) | Structure reduction |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | loop | cached baseline | 5 | 0.583 | — | 0.787 | — | 1.013 | 17.8 | 16.9 | — |
| 4 | loop | FEC threshold 0.20 | 5 | 0.518 | -11.0% | 0.695 | -11.8% | 0.824 | 17.7 | 9.0 | +46.6% |
| 4 | reach | cached baseline | 5 | 0.831 | — | 1.249 | — | 1.834 | 18.0 | 16.9 | — |
| 4 | reach | FEC threshold 0.20 | 5 | 0.894 | +7.6% | 1.559 | +24.8% | 1.800 | 18.0 | 9.0 | +46.6% |
| 8 | loop | cached baseline | 5 | 2.436 | — | 2.871 | — | 3.658 | 22.8 | 94.7 | — |
| 8 | loop | FEC threshold 0.20 | 5 | 1.868 | -23.3% | 3.874 | +34.9% | 6.021 | 23.0 | 43.5 | +54.1% |
| 8 | reach | cached baseline | 5 | 9.880 | — | 14.418 | — | 20.726 | 25.2 | 94.7 | — |
| 8 | reach | FEC threshold 0.20 | 5 | 13.719 | +38.9% | 20.396 | +41.5% | 28.198 | 25.1 | 43.5 | +54.1% |
| 16 | loop | cached baseline | 5 | 16.054 | — | 33.919 | — | 37.836 | 99.3 | 626.8 | — |
| 16 | loop | FEC threshold 0.20 | 5 | 10.781 | -32.8% | 21.175 | -37.6% | 27.048 | 99.2 | 296.3 | +52.7% |
| 16 | reach | cached baseline | 5 | 496.979 | — | 952.993 | — | 1058.208 | 134.8 | 626.8 | — |
| 16 | reach | FEC threshold 0.20 | 5 | 488.180 | -1.8% | 1027.461 | +7.8% | 1060.737 | 134.6 | 296.3 | +52.7% |

## Completeness

All configurations contain the expected number of independent seeds.

## Interpretation

- Compare each FEC threshold only with the cached baseline at the same topology and track.
- Fresh-process RSS is configuration-specific and does not inherit retained allocations from a preceding threshold or track.
- FEC structure bytes exclude interpreter/runtime and verification-cache memory.
- A threshold is suitable only when memory reduction and both median and tail latency are acceptable.
