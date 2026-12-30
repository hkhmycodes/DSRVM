# Isolated FEC benchmark comparison

Each row is from an independent Python process. Latencies are averaged across the seed-specific medians; P95/P99 and RSS are averaged across the corresponding seed runs. Structure bytes are averaged across snapshots and seeds.

Expected independent seeds per configuration: 5.

| k | Track | Configuration | Seeds | Update median (ms) | Median change | P95 (ms) | P95 change | P99 (ms) | Peak RSS (MiB) | Structure (KiB) | Structure reduction |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | loop | cached baseline | 5 | 0.733 | — | 0.968 | — | 1.183 | 17.7 | 16.9 | — |
| 4 | loop | FEC threshold 0.00 | 5 | 1.046 | +42.8% | 1.595 | +64.8% | 1.937 | 17.7 | 8.2 | +51.6% |
| 4 | loop | FEC threshold 0.10 | 5 | 0.930 | +26.9% | 1.228 | +26.9% | 1.318 | 17.7 | 8.6 | +49.3% |
| 4 | loop | FEC threshold 0.20 | 5 | 0.936 | +27.8% | 1.227 | +26.7% | 1.332 | 17.7 | 8.6 | +49.3% |
| 4 | loop | FEC threshold 0.30 | 5 | 0.937 | +27.8% | 1.195 | +23.4% | 1.384 | 17.7 | 8.6 | +49.3% |
| 4 | loop | FEC threshold 0.40 | 5 | 0.778 | +6.2% | 1.164 | +20.2% | 1.319 | 17.7 | 8.6 | +49.3% |
| 4 | loop | FEC threshold 0.50 | 5 | 0.811 | +10.7% | 1.149 | +18.6% | 1.367 | 17.7 | 8.6 | +49.3% |
| 4 | reach | cached baseline | 5 | 0.846 | — | 1.430 | — | 1.782 | 18.0 | 16.9 | — |
| 4 | reach | FEC threshold 0.00 | 5 | 1.123 | +32.7% | 1.603 | +12.1% | 1.937 | 17.9 | 8.2 | +51.6% |
| 4 | reach | FEC threshold 0.10 | 5 | 1.371 | +62.1% | 2.209 | +54.5% | 3.115 | 18.0 | 8.6 | +49.3% |
| 4 | reach | FEC threshold 0.20 | 5 | 1.390 | +64.4% | 2.228 | +55.8% | 2.772 | 17.9 | 8.6 | +49.3% |
| 4 | reach | FEC threshold 0.30 | 5 | 1.635 | +93.3% | 2.426 | +69.6% | 3.351 | 18.0 | 8.6 | +49.3% |
| 4 | reach | FEC threshold 0.40 | 5 | 1.855 | +119.3% | 3.071 | +114.8% | 6.013 | 18.0 | 8.6 | +49.3% |
| 4 | reach | FEC threshold 0.50 | 5 | 1.587 | +87.6% | 2.352 | +64.5% | 2.941 | 18.0 | 8.6 | +49.3% |
| 8 | loop | cached baseline | 5 | 3.367 | — | 4.620 | — | 4.946 | 22.9 | 94.7 | — |
| 8 | loop | FEC threshold 0.00 | 5 | 4.240 | +25.9% | 5.912 | +27.9% | 6.185 | 22.9 | 36.1 | +61.9% |
| 8 | loop | FEC threshold 0.10 | 5 | 4.189 | +24.4% | 5.934 | +28.4% | 7.952 | 23.1 | 36.8 | +61.1% |
| 8 | loop | FEC threshold 0.20 | 5 | 4.764 | +41.5% | 5.800 | +25.5% | 6.096 | 23.0 | 38.1 | +59.7% |
| 8 | loop | FEC threshold 0.30 | 5 | 3.298 | -2.0% | 3.920 | -15.2% | 4.031 | 22.9 | 38.1 | +59.7% |
| 8 | loop | FEC threshold 0.40 | 5 | 5.560 | +65.2% | 7.444 | +61.1% | 9.460 | 23.0 | 38.1 | +59.7% |
| 8 | loop | FEC threshold 0.50 | 5 | 3.349 | -0.5% | 3.961 | -14.3% | 4.937 | 23.0 | 38.1 | +59.7% |
| 8 | reach | cached baseline | 5 | 12.658 | — | 22.949 | — | 27.686 | 25.2 | 94.7 | — |
| 8 | reach | FEC threshold 0.00 | 5 | 13.499 | +6.6% | 26.379 | +14.9% | 35.812 | 25.0 | 36.1 | +61.9% |
| 8 | reach | FEC threshold 0.10 | 5 | 15.468 | +22.2% | 25.592 | +11.5% | 34.398 | 25.2 | 36.8 | +61.1% |
| 8 | reach | FEC threshold 0.20 | 5 | 17.947 | +41.8% | 27.618 | +20.3% | 33.531 | 25.1 | 38.1 | +59.7% |
| 8 | reach | FEC threshold 0.30 | 5 | 11.502 | -9.1% | 19.219 | -16.3% | 29.437 | 25.1 | 38.1 | +59.7% |
| 8 | reach | FEC threshold 0.40 | 5 | 16.834 | +33.0% | 28.950 | +26.2% | 38.087 | 25.0 | 38.1 | +59.7% |
| 8 | reach | FEC threshold 0.50 | 5 | 13.436 | +6.1% | 22.852 | -0.4% | 29.160 | 25.0 | 38.1 | +59.7% |
| 16 | loop | cached baseline | 5 | 16.456 | — | 35.719 | — | 38.700 | 99.5 | 626.8 | — |
| 16 | loop | FEC threshold 0.00 | 5 | 29.020 | +76.3% | 42.187 | +18.1% | 46.065 | 99.4 | 214.9 | +65.7% |
| 16 | loop | FEC threshold 0.10 | 5 | 26.991 | +64.0% | 41.870 | +17.2% | 49.623 | 99.4 | 214.9 | +65.7% |
| 16 | loop | FEC threshold 0.20 | 5 | 24.163 | +46.8% | 48.598 | +36.1% | 60.738 | 99.5 | 214.9 | +65.7% |
| 16 | loop | FEC threshold 0.30 | 5 | 28.766 | +74.8% | 46.608 | +30.5% | 51.081 | 99.4 | 214.9 | +65.7% |
| 16 | loop | FEC threshold 0.40 | 5 | 25.207 | +53.2% | 42.612 | +19.3% | 43.833 | 99.4 | 229.8 | +63.3% |
| 16 | loop | FEC threshold 0.50 | 5 | 20.913 | +27.1% | 44.602 | +24.9% | 46.488 | 99.3 | 229.8 | +63.3% |
| 16 | reach | cached baseline | 5 | 511.195 | — | 1044.087 | — | 1154.561 | 134.9 | 626.8 | — |
| 16 | reach | FEC threshold 0.00 | 5 | 551.124 | +7.8% | 1023.004 | -2.0% | 1091.986 | 135.0 | 214.9 | +65.7% |
| 16 | reach | FEC threshold 0.10 | 5 | 533.418 | +4.3% | 1023.392 | -2.0% | 1208.945 | 134.9 | 214.9 | +65.7% |
| 16 | reach | FEC threshold 0.20 | 5 | 563.547 | +10.2% | 1014.433 | -2.8% | 1121.921 | 134.9 | 214.9 | +65.7% |
| 16 | reach | FEC threshold 0.30 | 5 | 544.670 | +6.5% | 1074.078 | +2.9% | 1211.445 | 135.0 | 214.9 | +65.7% |
| 16 | reach | FEC threshold 0.40 | 5 | 609.949 | +19.3% | 1067.718 | +2.3% | 1155.281 | 134.8 | 229.8 | +63.3% |
| 16 | reach | FEC threshold 0.50 | 5 | 575.936 | +12.7% | 1058.685 | +1.4% | 1148.733 | 134.7 | 229.8 | +63.3% |

## Completeness

All configurations contain the expected number of independent seeds.

## Interpretation

- Compare each FEC threshold only with the cached baseline at the same topology and track.
- Fresh-process RSS is configuration-specific and does not inherit retained allocations from a preceding threshold or track.
- FEC structure bytes exclude interpreter/runtime and verification-cache memory.
- A threshold is suitable only when memory reduction and both median and tail latency are acceptable.
