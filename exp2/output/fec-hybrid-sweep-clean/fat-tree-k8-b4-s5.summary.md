# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `aac93febc5ea3c6c776a5c4e457ca50b04ddda3d06cbc8bfc5c929a44f8e3c93`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 25.0029 | 10.2531 | 12.1320 | 23.4580 | 3.00 | 0.349 | 25.3 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| reach | incremental-fec | 1 | 0.00 | 24.5873 | 11.3623 | 14.7405 | 28.1914 | 3.00 | 0.349 | 26.4 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| reach | incremental-fec | 1 | 0.10 | 33.3908 | 16.0333 | 27.2936 | 39.2969 | 3.00 | 0.349 | 27.5 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| reach | incremental-fec | 1 | 0.20 | 28.9466 | 11.8845 | 23.9500 | 46.5870 | 3.00 | 0.349 | 28.0 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.30 | 24.7097 | 11.5259 | 14.5230 | 24.5471 | 3.00 | 0.349 | 28.8 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.40 | 30.9479 | 13.4670 | 17.3915 | 19.2748 | 3.00 | 0.349 | 29.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.50 | 25.6032 | 11.3958 | 14.9556 | 15.0304 | 3.00 | 0.349 | 30.2 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec-cached | 1 | — | 21.7876 | 2.1411 | 3.0622 | 3.6916 | 3.00 | 0.349 | 30.4 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| loop | incremental-fec | 1 | 0.00 | 23.5320 | 3.0961 | 3.4906 | 3.6309 | 3.00 | 0.349 | 30.4 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| loop | incremental-fec | 1 | 0.10 | 52.3696 | 7.0248 | 9.3511 | 9.7388 | 3.00 | 0.349 | 30.4 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| loop | incremental-fec | 1 | 0.20 | 24.9658 | 3.1271 | 3.6142 | 3.9801 | 3.00 | 0.349 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.30 | 25.5297 | 3.4336 | 5.1113 | 5.4389 | 3.00 | 0.349 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.40 | 24.0350 | 3.2867 | 4.1153 | 7.3780 | 3.00 | 0.349 | 30.7 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.50 | 24.8973 | 3.2504 | 5.0382 | 14.7499 | 3.00 | 0.349 | 30.7 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |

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
