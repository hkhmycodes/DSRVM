# Matched FEC baseline comparison

All five engines used byte-identical workload JSON for each topology and seed. Independent graph-walk verdicts matched at every snapshot. Latencies are arithmetic means of seed-level medians; P95/P99 are means of seed-level percentiles, not pooled percentiles.

Primary non-FEC comparator: incremental-safe-set. The frozen incremental-fec-cached engine isolates the representation/index optimization. Rebuild and incremental-interval are context baselines.

| k | Track | Engine | Seeds | Build (ms) | Initial verify (ms) | Update median (ms) | P95 (ms) | P99 (ms) | Peak RSS (MiB) | FEC structure (KiB) | Median change vs Safe-Set | P95 change vs Safe-Set |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | loop | rebuild | 5 | 4.125 | 1.005 | 5.300 | 6.154 | 6.343 | 19.22 | — | +1262.3% | +1037.2% |
| 4 | loop | incremental-interval | 5 | 5.219 | 1.220 | 0.479 | 0.586 | 0.626 | 18.92 | — | +23.1% | +8.3% |
| 4 | loop | incremental-safe-set | 5 | 5.749 | 1.194 | 0.389 | 0.541 | 0.594 | 18.97 | — | +0.0% | +0.0% |
| 4 | loop | incremental-fec-cached | 5 | 6.340 | 2.845 | 0.968 | 1.170 | 1.235 | 18.94 | 18.5 | +148.8% | +116.3% |
| 4 | loop | incremental-fec | 5 | 7.624 | 2.359 | 0.849 | 1.187 | 1.289 | 18.91 | 10.6 | +118.2% | +119.3% |
| 4 | reach | rebuild | 5 | 6.252 | 3.594 | 10.065 | 12.025 | 12.726 | 19.66 | — | +653.1% | +624.1% |
| 4 | reach | incremental-interval | 5 | 5.183 | 2.992 | 1.258 | 1.671 | 1.770 | 19.48 | — | -5.9% | +0.6% |
| 4 | reach | incremental-safe-set | 5 | 5.662 | 4.683 | 1.336 | 1.661 | 1.754 | 19.47 | — | +0.0% | +0.0% |
| 4 | reach | incremental-fec-cached | 5 | 6.586 | 1.656 | 1.760 | 2.201 | 2.393 | 19.23 | 18.5 | +31.7% | +32.5% |
| 4 | reach | incremental-fec | 5 | 5.839 | 1.624 | 1.342 | 1.686 | 1.764 | 19.24 | 10.6 | +0.4% | +1.5% |
| 8 | loop | rebuild | 5 | 71.808 | 13.956 | 93.251 | 192.945 | 204.010 | 44.87 | — | +5617.9% | +5842.4% |
| 8 | loop | incremental-interval | 5 | 125.075 | 23.018 | 2.292 | 4.561 | 5.277 | 40.88 | — | +40.5% | +40.5% |
| 8 | loop | incremental-safe-set | 5 | 119.156 | 19.313 | 1.631 | 3.247 | 4.500 | 41.18 | — | +0.0% | +0.0% |
| 8 | loop | incremental-fec-cached | 5 | 97.180 | 39.470 | 4.814 | 10.762 | 12.355 | 40.40 | 120.7 | +195.2% | +231.5% |
| 8 | loop | incremental-fec | 5 | 105.404 | 35.829 | 3.666 | 8.472 | 10.766 | 40.17 | 67.5 | +124.8% | +160.9% |
| 8 | reach | rebuild | 5 | 99.830 | 62.999 | 153.846 | 310.194 | 321.008 | 49.79 | — | +1283.8% | +723.9% |
| 8 | reach | incremental-interval | 5 | 95.177 | 67.086 | 11.322 | 43.350 | 52.232 | 46.68 | — | +1.8% | +15.1% |
| 8 | reach | incremental-safe-set | 5 | 85.465 | 92.587 | 11.118 | 37.651 | 46.943 | 47.62 | — | +0.0% | +0.0% |
| 8 | reach | incremental-fec-cached | 5 | 111.224 | 43.491 | 41.100 | 85.528 | 109.000 | 42.84 | 120.7 | +269.7% | +127.2% |
| 8 | reach | incremental-fec | 5 | 118.130 | 45.194 | 36.120 | 79.452 | 99.651 | 42.74 | 67.5 | +224.9% | +111.0% |
| 16 | loop | rebuild | 5 | 1632.502 | 283.192 | 1964.079 | 2383.566 | 2449.780 | 450.33 | — | +31869.3% | +17810.4% |
| 16 | loop | incremental-interval | 5 | 1903.876 | 206.813 | 7.603 | 15.040 | 15.810 | 390.68 | — | +23.7% | +13.0% |
| 16 | loop | incremental-safe-set | 5 | 1627.104 | 269.547 | 6.144 | 13.308 | 14.884 | 393.63 | — | +0.0% | +0.0% |
| 16 | loop | incremental-fec-cached | 5 | 1756.747 | 934.606 | 41.823 | 92.531 | 99.286 | 381.24 | 912.8 | +580.8% | +595.3% |
| 16 | loop | incremental-fec | 5 | 1859.476 | 547.996 | 34.913 | 78.490 | 88.680 | 380.74 | 748.6 | +468.3% | +489.8% |
| 16 | reach | rebuild | 5 | 1589.305 | 1222.531 | 2927.916 | 3586.215 | 3738.021 | 527.64 | — | +1276.6% | +410.6% |
| 16 | reach | incremental-interval | 5 | 1503.211 | 1352.342 | 154.597 | 689.547 | 794.084 | 476.74 | — | -27.3% | -1.8% |
| 16 | reach | incremental-safe-set | 5 | 1705.618 | 1712.077 | 212.684 | 702.355 | 746.910 | 491.97 | — | +0.0% | +0.0% |
| 16 | reach | incremental-fec-cached | 5 | 1366.415 | 2042.055 | 1891.468 | 2605.726 | 2795.248 | 415.41 | 912.8 | +789.3% | +271.0% |
| 16 | reach | incremental-fec | 5 | 2083.520 | 2329.141 | 2217.630 | 2768.412 | 3052.239 | 414.94 | 748.6 | +942.7% | +294.2% |

## Where the hybrid wins

- **k=4, loop:** no latency win over Safe-Set (median +118.2%, P95 +119.3%).
- **k=4, reach:** no latency win over Safe-Set (median +0.4%, P95 +1.5%).
- **k=8, loop:** no latency win over Safe-Set (median +124.8%, P95 +160.9%).
- **k=8, reach:** no latency win over Safe-Set (median +224.9%, P95 +111.0%).
- **k=16, loop:** no latency win over Safe-Set (median +468.3%, P95 +489.8%).
- **k=16, reach:** no latency win over Safe-Set (median +942.7%, P95 +294.2%).

## Interpretation

FEC grouping is most promising when packet-class multiplicity is high relative to the number of distinct local forwarding actions per device, so many classes share one successor-labelled mask. The direct successor array should particularly help repeated (device, class) next-hop lookups in loop checking and old/new dependency closure. Sparse updates are favorable when the changed Safe Set remains a small fraction of all sources.

Do not infer a speedup from FEC-structure bytes alone. Compare total process-tree RSS separately. Broad update batches, high local-action diversity, small class counts, or reachability workloads dominated by broad graph traversal can erase the advantage. Prefix-multiplicity workloads deliberately stress the favorable structural regime; their measured results, not their design, determine whether the hypothesis is supported.

Validated engine/track/seed comparisons: 150. Topologies: [4, 8, 16]. Seeds: [1, 2, 3, 4, 5]. Tracks: ['loop', 'reach'].
Workload hashes by topology/seed: 15.

Aggregate CSV: fec_baseline_aggregate.csv.
