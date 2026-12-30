# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `76e28cb2b7053769aaa45eb2a7f1ea4a148cbc8ab2aa287f021a23351f33400c`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 1.6798 | 0.7840 | 1.0201 | 1.5468 | 3.00 | 0.408 | 17.8 | 0.0 | 20.0 | 0 | 8832 | 8442 | 17274 |
| reach | incremental-fec | 1 | 0.00 | 2.2363 | 1.1897 | 1.5147 | 4.8619 | 3.00 | 0.408 | 18.5 | 68.0 | 0.0 | 136 | 0 | 3424 | 8356 |
| reach | incremental-fec | 1 | 0.10 | 1.9415 | 1.0775 | 1.8886 | 6.6570 | 3.00 | 0.408 | 18.8 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.20 | 2.0380 | 1.0532 | 1.2848 | 1.4403 | 3.00 | 0.408 | 18.8 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.30 | 1.9338 | 1.1131 | 1.3678 | 2.5485 | 3.00 | 0.408 | 19.1 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.40 | 1.8926 | 1.0743 | 1.2633 | 1.2802 | 3.00 | 0.408 | 19.1 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| reach | incremental-fec | 1 | 0.50 | 2.1483 | 2.1572 | 4.7382 | 10.6194 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec-cached | 1 | — | 3.8965 | 1.2784 | 1.8788 | 2.3214 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 8832 | 8442 | 17274 |
| loop | incremental-fec | 1 | 0.00 | 5.4451 | 2.1758 | 3.4865 | 4.1097 | 3.00 | 0.408 | 19.3 | 68.0 | 0.0 | 136 | 0 | 3424 | 8356 |
| loop | incremental-fec | 1 | 0.10 | 4.5035 | 1.8711 | 2.3339 | 2.4647 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.20 | 4.6581 | 1.8334 | 2.1390 | 18.0867 | 3.00 | 0.408 | 19.3 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.30 | 4.4461 | 1.8055 | 2.1536 | 2.4405 | 3.00 | 0.408 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.40 | 4.6155 | 1.8859 | 2.8402 | 8.7495 | 3.00 | 0.408 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |
| loop | incremental-fec | 1 | 0.50 | 4.4400 | 1.8657 | 2.3982 | 2.5620 | 3.00 | 0.408 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8760 |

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
