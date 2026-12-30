# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `5fe88794792828620b94c696009197d308c4b086dc3aa543f3984b1b9edb3c0f`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 1.8854 | 0.7728 | 1.0846 | 1.7789 | 3.00 | 0.388 | 18.0 | 0.0 | 20.0 | 0 | 8823 | 8434 | 17257 |
| reach | incremental-fec | 1 | 0.00 | 2.4334 | 1.2522 | 1.6032 | 1.6323 | 3.00 | 0.388 | 18.7 | 67.9 | 0.0 | 136 | 0 | 3424 | 8355 |
| reach | incremental-fec | 1 | 0.10 | 2.0927 | 1.0930 | 1.3127 | 1.5483 | 3.00 | 0.388 | 18.7 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.20 | 2.0508 | 1.0819 | 1.3988 | 1.4512 | 3.00 | 0.388 | 19.1 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.30 | 2.2000 | 1.0972 | 1.4070 | 1.6214 | 3.00 | 0.388 | 19.1 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.40 | 2.0543 | 1.0991 | 1.3793 | 1.4035 | 3.00 | 0.388 | 19.4 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.50 | 2.2054 | 1.1175 | 1.4053 | 1.4146 | 3.00 | 0.388 | 19.5 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec-cached | 1 | — | 1.8072 | 0.5579 | 0.6579 | 1.0526 | 3.00 | 0.388 | 19.5 | 0.0 | 20.0 | 0 | 8823 | 8434 | 17257 |
| loop | incremental-fec | 1 | 0.00 | 2.4632 | 0.9418 | 1.0965 | 1.1783 | 3.00 | 0.388 | 19.5 | 67.9 | 0.0 | 136 | 0 | 3424 | 8355 |
| loop | incremental-fec | 1 | 0.10 | 2.1472 | 0.8366 | 1.0487 | 1.2154 | 3.00 | 0.388 | 19.5 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.20 | 2.0943 | 0.8423 | 1.0376 | 1.1755 | 3.00 | 0.388 | 19.5 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.30 | 2.1826 | 0.8422 | 0.9177 | 1.0742 | 3.00 | 0.388 | 19.7 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.40 | 2.1759 | 0.8379 | 1.0746 | 1.2583 | 3.00 | 0.388 | 19.7 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.50 | 2.1627 | 0.8142 | 1.0202 | 1.0325 | 3.00 | 0.388 | 19.7 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |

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
