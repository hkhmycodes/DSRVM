# Isolated FEC benchmark comparison

Each row is from an independent Python process. Latencies are averaged across the seed-specific medians; P95/P99 and RSS are averaged across the corresponding seed runs. Structure bytes are averaged across snapshots and seeds.

Expected independent seeds per configuration: 5.

| k | Track | Configuration | Seeds | Update median (ms) | Median change | P95 (ms) | P95 change | P99 (ms) | Peak RSS (MiB) | Structure (KiB) | Structure reduction |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | loop | cached baseline | 5 | 0.320 | — | 0.494 | — | 0.797 | 23.0 | 17.9 | — |
| 4 | loop | FEC threshold 0.00 | 5 | 0.368 | +15.0% | 0.458 | -7.2% | 0.854 | 23.1 | 9.6 | +46.5% |
| 4 | loop | FEC threshold 0.10 | 5 | 0.368 | +15.0% | 0.479 | -3.1% | 0.524 | 23.0 | 9.6 | +46.5% |
| 4 | loop | FEC threshold 0.20 | 5 | 0.354 | +10.6% | 0.498 | +0.7% | 2.146 | 23.1 | 9.8 | +44.9% |
| 4 | loop | FEC threshold 0.30 | 5 | 0.308 | -3.7% | 0.402 | -18.7% | 0.466 | 23.0 | 11.0 | +38.4% |
| 4 | loop | FEC threshold 0.40 | 5 | 0.316 | -1.2% | 0.409 | -17.2% | 0.467 | 23.0 | 11.0 | +38.4% |
| 4 | loop | FEC threshold 0.50 | 5 | 0.314 | -1.8% | 0.404 | -18.3% | 0.480 | 22.9 | 11.0 | +38.4% |
| 4 | reach | cached baseline | 5 | 0.506 | — | 0.723 | — | 0.752 | 23.8 | 17.9 | — |
| 4 | reach | FEC threshold 0.00 | 5 | 0.605 | +19.5% | 0.752 | +3.9% | 0.818 | 23.2 | 9.6 | +46.5% |
| 4 | reach | FEC threshold 0.10 | 5 | 0.617 | +21.9% | 0.851 | +17.7% | 1.059 | 23.3 | 9.6 | +46.5% |
| 4 | reach | FEC threshold 0.20 | 5 | 0.586 | +15.8% | 0.786 | +8.7% | 0.875 | 23.3 | 9.8 | +44.9% |
| 4 | reach | FEC threshold 0.30 | 5 | 0.546 | +7.8% | 0.807 | +11.6% | 1.014 | 23.4 | 11.0 | +38.4% |
| 4 | reach | FEC threshold 0.40 | 5 | 0.558 | +10.2% | 0.694 | -4.0% | 0.969 | 23.3 | 11.0 | +38.4% |
| 4 | reach | FEC threshold 0.50 | 5 | 0.555 | +9.6% | 0.709 | -2.0% | 0.783 | 23.3 | 11.0 | +38.4% |
| 8 | loop | cached baseline | 5 | 1.314 | — | 1.516 | — | 4.534 | 28.1 | 99.7 | — |
| 8 | loop | FEC threshold 0.00 | 5 | 1.089 | -17.1% | 1.355 | -10.6% | 2.520 | 28.2 | 45.2 | +54.6% |
| 8 | loop | FEC threshold 0.10 | 5 | 1.050 | -20.0% | 1.364 | -10.1% | 1.424 | 28.1 | 45.2 | +54.6% |
| 8 | loop | FEC threshold 0.20 | 5 | 1.052 | -19.9% | 1.270 | -16.2% | 1.352 | 28.1 | 48.2 | +51.6% |
| 8 | loop | FEC threshold 0.30 | 5 | 1.063 | -19.1% | 1.191 | -21.5% | 1.269 | 28.2 | 51.0 | +48.8% |
| 8 | loop | FEC threshold 0.40 | 5 | 1.030 | -21.6% | 1.306 | -13.9% | 3.529 | 28.2 | 51.0 | +48.8% |
| 8 | loop | FEC threshold 0.50 | 5 | 1.030 | -21.6% | 1.284 | -15.3% | 1.455 | 28.1 | 51.0 | +48.8% |
| 8 | reach | cached baseline | 5 | 7.346 | — | 10.235 | — | 12.462 | 30.6 | 99.7 | — |
| 8 | reach | FEC threshold 0.00 | 5 | 7.254 | -1.2% | 8.689 | -15.1% | 9.135 | 30.5 | 45.2 | +54.6% |
| 8 | reach | FEC threshold 0.10 | 5 | 6.802 | -7.4% | 8.152 | -20.4% | 9.087 | 30.6 | 45.2 | +54.6% |
| 8 | reach | FEC threshold 0.20 | 5 | 6.688 | -9.0% | 8.089 | -21.0% | 8.506 | 30.5 | 48.2 | +51.6% |
| 8 | reach | FEC threshold 0.30 | 5 | 6.823 | -7.1% | 8.312 | -18.8% | 10.049 | 30.5 | 51.0 | +48.8% |
| 8 | reach | FEC threshold 0.40 | 5 | 6.690 | -8.9% | 8.207 | -19.8% | 8.843 | 30.6 | 51.0 | +48.8% |
| 8 | reach | FEC threshold 0.50 | 5 | 6.718 | -8.5% | 8.063 | -21.2% | 8.489 | 30.6 | 51.0 | +48.8% |
| 16 | loop | cached baseline | 5 | 10.457 | — | 13.000 | — | 14.684 | 106.4 | 649.8 | — |
| 16 | loop | FEC threshold 0.00 | 5 | 7.652 | -26.8% | 9.101 | -30.0% | 11.477 | 106.0 | 317.1 | +51.2% |
| 16 | loop | FEC threshold 0.10 | 5 | 7.647 | -26.9% | 9.952 | -23.4% | 12.446 | 106.1 | 322.3 | +50.4% |
| 16 | loop | FEC threshold 0.20 | 5 | 7.624 | -27.1% | 10.281 | -20.9% | 11.730 | 105.9 | 322.3 | +50.4% |
| 16 | loop | FEC threshold 0.30 | 5 | 7.564 | -27.7% | 8.598 | -33.9% | 9.499 | 105.6 | 322.3 | +50.4% |
| 16 | loop | FEC threshold 0.40 | 5 | 7.607 | -27.3% | 9.769 | -24.9% | 14.558 | 106.1 | 344.6 | +47.0% |
| 16 | loop | FEC threshold 0.50 | 5 | 7.534 | -27.9% | 9.019 | -30.6% | 11.902 | 106.0 | 344.6 | +47.0% |
| 16 | reach | cached baseline | 5 | 357.866 | — | 476.303 | — | 493.601 | 139.7 | 649.8 | — |
| 16 | reach | FEC threshold 0.00 | 5 | 375.571 | +4.9% | 523.629 | +9.9% | 555.792 | 139.9 | 317.1 | +51.2% |
| 16 | reach | FEC threshold 0.10 | 5 | 387.504 | +8.3% | 565.592 | +18.7% | 643.096 | 139.6 | 322.3 | +50.4% |
| 16 | reach | FEC threshold 0.20 | 5 | 374.084 | +4.5% | 530.051 | +11.3% | 561.485 | 139.7 | 322.3 | +50.4% |
| 16 | reach | FEC threshold 0.30 | 5 | 387.172 | +8.2% | 550.961 | +15.7% | 568.169 | 139.6 | 322.3 | +50.4% |
| 16 | reach | FEC threshold 0.40 | 5 | 382.748 | +7.0% | 522.411 | +9.7% | 549.687 | 139.5 | 344.6 | +47.0% |
| 16 | reach | FEC threshold 0.50 | 5 | 377.490 | +5.5% | 518.021 | +8.8% | 575.539 | 139.8 | 344.6 | +47.0% |

## Completeness

All configurations contain the expected number of independent seeds.

## Interpretation

- Compare each FEC threshold only with the cached baseline at the same topology and track.
- Fresh-process RSS is configuration-specific and does not inherit retained allocations from a preceding threshold or track.
- FEC structure bytes exclude interpreter/runtime and verification-cache memory.
- A threshold is suitable only when memory reduction and both median and tail latency are acceptable.
