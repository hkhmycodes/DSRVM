# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `3206393dbab4eb3fc094ac9ca27892a4f6fd8e543dcc9385daab0e4734991205`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 22.4266 | 10.7624 | 20.0477 | 21.8853 | 3.00 | 0.342 | 25.3 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| reach | incremental-fec | 1 | 0.00 | 24.8141 | 11.8229 | 21.2165 | 23.0970 | 3.00 | 0.342 | 26.3 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| reach | incremental-fec | 1 | 0.10 | 24.2902 | 10.9453 | 13.4086 | 27.6393 | 3.00 | 0.342 | 27.4 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| reach | incremental-fec | 1 | 0.20 | 24.7415 | 11.2642 | 16.1506 | 23.2106 | 3.00 | 0.342 | 28.0 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.30 | 23.2723 | 10.6448 | 13.9881 | 24.0349 | 3.00 | 0.342 | 28.8 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.40 | 52.1360 | 22.6677 | 28.3820 | 30.4213 | 3.00 | 0.342 | 29.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.50 | 23.9144 | 10.3902 | 12.7044 | 12.8204 | 3.00 | 0.342 | 30.1 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec-cached | 1 | — | 21.8726 | 1.9443 | 2.5800 | 3.0896 | 3.00 | 0.342 | 30.4 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| loop | incremental-fec | 1 | 0.00 | 23.8457 | 2.9888 | 3.3314 | 3.3579 | 3.00 | 0.342 | 30.4 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| loop | incremental-fec | 1 | 0.10 | 52.8452 | 6.4679 | 7.3824 | 7.8651 | 3.00 | 0.342 | 30.4 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| loop | incremental-fec | 1 | 0.20 | 23.4501 | 2.9546 | 3.2761 | 3.7292 | 3.00 | 0.342 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.30 | 23.5772 | 2.9627 | 3.6875 | 4.2419 | 3.00 | 0.342 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.40 | 22.9872 | 2.8872 | 3.2847 | 3.3747 | 3.00 | 0.342 | 30.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.50 | 23.2279 | 2.9284 | 3.4013 | 3.8790 | 3.00 | 0.342 | 30.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |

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
