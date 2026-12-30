# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `37f4665e29ecd65c07ace0db1b67dec26e35980cc33a9cd25bd589d1f533ff83`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 1.7223 | 0.8483 | 1.0409 | 1.5114 | 3.00 | 0.442 | 18.1 | 0.0 | 20.0 | 0 | 8832 | 8442 | 17274 |
| reach | incremental-fec | 1 | 0.00 | 2.2434 | 1.3465 | 1.7371 | 1.7437 | 3.00 | 0.442 | 18.8 | 68.0 | 0.0 | 136 | 0 | 3424 | 8356 |
| reach | incremental-fec | 1 | 0.10 | 1.9674 | 1.1836 | 1.5448 | 1.5652 | 3.00 | 0.442 | 18.8 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.20 | 1.9234 | 1.2108 | 1.4122 | 1.6486 | 3.00 | 0.442 | 19.2 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.30 | 2.0431 | 1.2117 | 1.5294 | 1.8714 | 3.00 | 0.442 | 19.2 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.40 | 2.0510 | 1.2530 | 1.4112 | 1.4554 | 3.00 | 0.442 | 19.4 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.50 | 1.9591 | 1.2079 | 1.3927 | 1.3965 | 3.00 | 0.442 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec-cached | 1 | — | 1.6895 | 0.5855 | 0.6972 | 0.7409 | 3.00 | 0.442 | 19.6 | 0.0 | 20.0 | 0 | 8832 | 8442 | 17274 |
| loop | incremental-fec | 1 | 0.00 | 2.2455 | 0.9540 | 1.1206 | 1.1362 | 3.00 | 0.442 | 19.6 | 68.0 | 0.0 | 136 | 0 | 3424 | 8356 |
| loop | incremental-fec | 1 | 0.10 | 1.9140 | 0.8568 | 0.9506 | 1.1423 | 3.00 | 0.442 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.20 | 2.0112 | 0.8482 | 0.9944 | 1.3301 | 3.00 | 0.442 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.30 | 2.0102 | 0.8372 | 0.9710 | 1.0191 | 3.00 | 0.442 | 19.9 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.40 | 1.9887 | 0.8677 | 1.1285 | 1.1664 | 3.00 | 0.442 | 19.9 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.50 | 1.9710 | 0.8510 | 0.9507 | 1.0036 | 3.00 | 0.442 | 19.9 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |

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
