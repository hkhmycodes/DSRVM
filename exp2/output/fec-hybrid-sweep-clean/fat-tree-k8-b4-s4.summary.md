# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `7303c910b202dc55a919e75fee25b466c7602266586caf248599538a0940c0e1`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 21.4874 | 9.7092 | 11.1536 | 18.3364 | 3.00 | 0.353 | 25.3 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| reach | incremental-fec | 1 | 0.00 | 23.8099 | 11.5002 | 27.0265 | 28.8361 | 3.00 | 0.353 | 26.4 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| reach | incremental-fec | 1 | 0.10 | 34.8208 | 14.6217 | 35.8711 | 57.5943 | 3.00 | 0.353 | 27.4 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| reach | incremental-fec | 1 | 0.20 | 26.7735 | 11.4149 | 26.0051 | 35.2288 | 3.00 | 0.353 | 28.0 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.30 | 23.3043 | 12.7306 | 28.0153 | 28.2478 | 3.00 | 0.353 | 28.8 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.40 | 23.7959 | 12.2361 | 26.3959 | 27.5546 | 3.00 | 0.353 | 29.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| reach | incremental-fec | 1 | 0.50 | 23.6053 | 11.2397 | 26.3712 | 28.8805 | 3.00 | 0.353 | 30.1 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec-cached | 1 | — | 49.1002 | 4.2993 | 4.7913 | 6.5134 | 3.00 | 0.353 | 30.4 | 0.0 | 80.0 | 0 | 49280 | 47707 | 96987 |
| loop | incremental-fec | 1 | 0.00 | 23.4256 | 3.0038 | 3.3244 | 3.8487 | 3.00 | 0.353 | 30.4 | 400.0 | 0.0 | 2000 | 0 | 15280 | 36960 |
| loop | incremental-fec | 1 | 0.10 | 52.0983 | 6.5609 | 7.3498 | 8.6473 | 3.00 | 0.353 | 30.4 | 64.4 | 48.0 | 322 | 14543 | 15280 | 37730 |
| loop | incremental-fec | 1 | 0.20 | 26.3731 | 3.1624 | 6.7023 | 9.9006 | 3.00 | 0.353 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.30 | 56.1781 | 6.7098 | 10.8698 | 13.2398 | 3.00 | 0.353 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.40 | 25.3935 | 3.1630 | 7.0625 | 7.2799 | 3.00 | 0.353 | 30.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |
| loop | incremental-fec | 1 | 0.50 | 26.9580 | 3.1874 | 3.9219 | 4.6765 | 3.00 | 0.353 | 30.6 | 0.0 | 80.0 | 0 | 23760 | 15280 | 39040 |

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
