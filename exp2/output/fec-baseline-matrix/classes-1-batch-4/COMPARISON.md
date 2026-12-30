# Matched FEC baseline comparison

All five engines used byte-identical workload JSON for each topology and seed. Independent graph-walk verdicts matched at every snapshot. Latencies are arithmetic means of seed-level medians; P95/P99 are means of seed-level percentiles, not pooled percentiles.

Primary non-FEC comparator: incremental-safe-set. The frozen incremental-fec-cached engine isolates the representation/index optimization. Rebuild and incremental-interval are context baselines.

| k | Track | Engine | Seeds | Build (ms) | Initial verify (ms) | Update median (ms) | P95 (ms) | P99 (ms) | Peak RSS (MiB) | FEC structure (KiB) | Median change vs Safe-Set | P95 change vs Safe-Set |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | loop | rebuild | 5 | 1.067 | 0.295 | 1.412 | 1.656 | 1.832 | 17.99 | — | +474.2% | +357.2% |
| 4 | loop | incremental-interval | 5 | 1.321 | 0.332 | 0.356 | 0.593 | 0.667 | 18.11 | — | +44.8% | +63.8% |
| 4 | loop | incremental-safe-set | 5 | 1.252 | 0.302 | 0.246 | 0.362 | 1.230 | 18.05 | — | +0.0% | +0.0% |
| 4 | loop | incremental-fec-cached | 5 | 1.766 | 0.704 | 0.520 | 0.694 | 0.725 | 17.96 | 16.9 | +111.6% | +91.6% |
| 4 | loop | incremental-fec | 5 | 2.363 | 0.612 | 0.509 | 0.660 | 0.780 | 18.04 | 9.0 | +107.2% | +82.3% |
| 4 | reach | rebuild | 5 | 1.071 | 0.914 | 1.965 | 2.400 | 2.806 | 18.40 | — | +102.3% | +93.7% |
| 4 | reach | incremental-interval | 5 | 1.475 | 1.189 | 0.924 | 1.292 | 1.515 | 18.28 | — | -4.9% | +4.2% |
| 4 | reach | incremental-safe-set | 5 | 1.517 | 1.679 | 0.971 | 1.239 | 1.287 | 18.34 | — | +0.0% | +0.0% |
| 4 | reach | incremental-fec-cached | 5 | 2.221 | 0.880 | 0.959 | 1.495 | 2.105 | 18.33 | 16.9 | -1.3% | +20.7% |
| 4 | reach | incremental-fec | 5 | 2.381 | 1.093 | 0.881 | 1.339 | 1.825 | 18.35 | 9.0 | -9.3% | +8.0% |
| 8 | loop | rebuild | 5 | 21.853 | 4.424 | 27.656 | 48.468 | 54.644 | 24.82 | — | +3740.5% | +5183.1% |
| 8 | loop | incremental-interval | 5 | 16.864 | 3.444 | 0.978 | 1.402 | 1.772 | 23.93 | — | +35.8% | +52.9% |
| 8 | loop | incremental-safe-set | 5 | 18.397 | 3.461 | 0.720 | 0.917 | 0.940 | 24.04 | — | +0.0% | +0.0% |
| 8 | loop | incremental-fec-cached | 5 | 38.373 | 15.799 | 2.831 | 3.887 | 4.457 | 23.77 | 94.7 | +293.1% | +323.7% |
| 8 | loop | incremental-fec | 5 | 30.765 | 9.237 | 1.683 | 2.172 | 2.451 | 23.85 | 43.5 | +133.7% | +136.8% |
| 8 | reach | rebuild | 5 | 22.679 | 18.736 | 45.807 | 86.435 | 101.351 | 28.44 | — | +362.5% | +320.9% |
| 8 | reach | incremental-interval | 5 | 23.054 | 18.608 | 9.410 | 21.093 | 26.855 | 27.80 | — | -5.0% | +2.7% |
| 8 | reach | incremental-safe-set | 5 | 23.963 | 27.531 | 9.905 | 20.536 | 29.043 | 28.12 | — | +0.0% | +0.0% |
| 8 | reach | incremental-fec-cached | 5 | 33.160 | 20.111 | 13.035 | 21.059 | 21.783 | 26.14 | 94.7 | +31.6% | +2.6% |
| 8 | reach | incremental-fec | 5 | 30.902 | 21.602 | 11.590 | 18.597 | 19.884 | 26.15 | 43.5 | +17.0% | -9.4% |
| 16 | loop | rebuild | 5 | 424.344 | 83.368 | 394.511 | 760.409 | 805.236 | 129.80 | — | +9822.8% | +8335.5% |
| 16 | loop | incremental-interval | 5 | 335.012 | 61.512 | 5.990 | 13.348 | 14.502 | 115.34 | — | +50.7% | +48.1% |
| 16 | loop | incremental-safe-set | 5 | 459.168 | 61.328 | 3.976 | 9.014 | 11.022 | 115.60 | — | +0.0% | +0.0% |
| 16 | loop | incremental-fec-cached | 5 | 428.850 | 180.261 | 14.897 | 32.048 | 34.100 | 113.33 | 626.8 | +274.7% | +255.5% |
| 16 | loop | incremental-fec | 5 | 508.998 | 135.845 | 11.253 | 23.785 | 25.375 | 112.83 | 296.3 | +183.0% | +163.9% |
| 16 | reach | rebuild | 5 | 383.523 | 465.644 | 776.826 | 1414.897 | 1481.109 | 180.39 | — | +232.1% | +211.2% |
| 16 | reach | incremental-interval | 5 | 376.851 | 393.946 | 244.084 | 473.602 | 505.602 | 175.27 | — | +4.3% | +4.2% |
| 16 | reach | incremental-safe-set | 5 | 475.496 | 630.545 | 233.915 | 454.726 | 487.028 | 179.09 | — | +0.0% | +0.0% |
| 16 | reach | incremental-fec-cached | 5 | 508.302 | 589.105 | 500.875 | 1011.633 | 1108.065 | 148.17 | 626.8 | +114.1% | +122.5% |
| 16 | reach | incremental-fec | 5 | 423.628 | 708.657 | 520.640 | 1035.020 | 1074.106 | 148.21 | 296.3 | +122.6% | +127.6% |

## Where the hybrid wins

- **k=4, loop:** no latency win over Safe-Set (median +107.2%, P95 +82.3%).
- **k=4, reach:** median improves, but P95 does not (median -9.3%, P95 +8.0%).
- **k=8, loop:** no latency win over Safe-Set (median +133.7%, P95 +136.8%).
- **k=8, reach:** no latency win over Safe-Set (median +17.0%, P95 -9.4%).
- **k=16, loop:** no latency win over Safe-Set (median +183.0%, P95 +163.9%).
- **k=16, reach:** no latency win over Safe-Set (median +122.6%, P95 +127.6%).

## Interpretation

FEC grouping is most promising when packet-class multiplicity is high relative to the number of distinct local forwarding actions per device, so many classes share one successor-labelled mask. The direct successor array should particularly help repeated (device, class) next-hop lookups in loop checking and old/new dependency closure. Sparse updates are favorable when the changed Safe Set remains a small fraction of all sources.

Do not infer a speedup from FEC-structure bytes alone. Compare total process-tree RSS separately. Broad update batches, high local-action diversity, small class counts, or reachability workloads dominated by broad graph traversal can erase the advantage. Prefix-multiplicity workloads deliberately stress the favorable structural regime; their measured results, not their design, determine whether the hypothesis is supported.

Validated engine/track/seed comparisons: 150. Topologies: [4, 8, 16]. Seeds: [1, 2, 3, 4, 5]. Tracks: ['loop', 'reach'].
Workload hashes by topology/seed: 15.

Aggregate CSV: fec_baseline_aggregate.csv.
