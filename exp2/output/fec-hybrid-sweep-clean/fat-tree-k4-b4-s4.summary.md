# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `5af0c1acd1b92f8c7d21cffb2b0186dd17d2e81b2663e72639541b56b2103703`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 1.6755 | 0.7986 | 1.1699 | 1.5985 | 3.00 | 0.408 | 17.9 | 0.0 | 20.0 | 0 | 8823 | 8434 | 17257 |
| reach | incremental-fec | 1 | 0.00 | 2.7074 | 1.3776 | 2.2966 | 3.4557 | 3.00 | 0.408 | 18.5 | 67.9 | 0.0 | 136 | 0 | 3424 | 8355 |
| reach | incremental-fec | 1 | 0.10 | 2.0745 | 1.0885 | 1.4244 | 1.5587 | 3.00 | 0.408 | 18.8 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.20 | 1.9271 | 1.1127 | 1.3284 | 1.6490 | 3.00 | 0.408 | 18.9 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.30 | 1.9837 | 1.0992 | 1.3039 | 1.5238 | 3.00 | 0.408 | 18.9 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.40 | 1.9965 | 1.0812 | 1.2661 | 1.2933 | 3.00 | 0.408 | 19.2 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.50 | 1.9893 | 1.1020 | 1.2602 | 1.2667 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec-cached | 1 | — | 1.7441 | 0.5275 | 0.7002 | 0.7048 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 8823 | 8434 | 17257 |
| loop | incremental-fec | 1 | 0.00 | 2.1605 | 0.8672 | 0.9597 | 0.9624 | 3.00 | 0.408 | 19.3 | 67.9 | 0.0 | 136 | 0 | 3424 | 8355 |
| loop | incremental-fec | 1 | 0.10 | 1.9758 | 0.8003 | 1.0383 | 1.0846 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.20 | 2.1325 | 0.8435 | 0.9405 | 0.9789 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.30 | 2.0537 | 0.8463 | 1.0022 | 1.1251 | 3.00 | 0.408 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.40 | 2.1163 | 0.8468 | 0.9205 | 0.9790 | 3.00 | 0.408 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.50 | 2.1137 | 0.8296 | 1.0413 | 1.1914 | 3.00 | 0.408 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |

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
