# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `df93c9f7efaa14dd35071cadecc42c38e0edfd4dbb6a4478dcc803aae02b516c`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 22.5317 | 10.1642 | 12.7094 | 20.5244 | 3.00 | 0.378 | 25.3 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| reach | incremental-fec | 1 | 0.00 | 53.6748 | 12.7623 | 28.4789 | 31.5032 | 3.00 | 0.378 | 26.2 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| reach | incremental-fec | 1 | 0.10 | 23.9989 | 12.3463 | 28.0362 | 53.2778 | 3.00 | 0.378 | 27.0 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| reach | incremental-fec | 1 | 0.20 | 24.7163 | 12.0151 | 28.6291 | 34.4436 | 3.00 | 0.378 | 27.8 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.30 | 23.8562 | 13.0700 | 35.4261 | 39.8363 | 3.00 | 0.378 | 28.7 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.40 | 24.5920 | 12.5727 | 29.7854 | 30.2106 | 3.00 | 0.378 | 29.5 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.50 | 33.3183 | 12.2105 | 27.4663 | 29.6109 | 3.00 | 0.378 | 30.1 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec-cached | 1 | — | 47.3721 | 2.0876 | 4.8962 | 5.0506 | 3.00 | 0.378 | 30.3 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| loop | incremental-fec | 1 | 0.00 | 25.5892 | 3.1827 | 7.1873 | 7.3445 | 3.00 | 0.378 | 30.3 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| loop | incremental-fec | 1 | 0.10 | 52.2016 | 6.8001 | 7.7605 | 9.1572 | 3.00 | 0.378 | 30.3 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| loop | incremental-fec | 1 | 0.20 | 23.9132 | 2.9958 | 3.5419 | 3.7309 | 3.00 | 0.378 | 30.3 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.30 | 54.1458 | 6.8464 | 7.4265 | 20.9987 | 3.00 | 0.378 | 30.3 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.40 | 24.4637 | 3.0772 | 7.0214 | 9.0834 | 3.00 | 0.378 | 30.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.50 | 23.7158 | 3.0320 | 3.3820 | 3.5903 | 3.00 | 0.378 | 30.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- `incremental-fec-cached` is a frozen copy of the prior cached-successor implementation and serves as a same-workload baseline. `incremental-fec` applies the new packed representation policy; its `--fec-min-savings` sweep requires a minimum estimated memory saving before selecting packed FEC. Compare thresholds against the cached baseline rather than treating one as optimal. Both engines are serial. The structure estimate reports mask, fallback, and successor-index storage; process-tree RSS remains the authority for total memory.
- The FEC update path merges sorted old/new successor indexes and batches packet-class partition remapping for newly introduced and retired boundaries.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
