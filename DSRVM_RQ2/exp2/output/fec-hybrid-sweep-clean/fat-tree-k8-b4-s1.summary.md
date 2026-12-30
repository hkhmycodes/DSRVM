# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `74e2edc5f799b597567bbb6aef8e2be2bfa16de73ab6f6f5a78f3a891898140c`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 24.9828 | 11.0198 | 24.0297 | 40.2067 | 3.00 | 0.353 | 25.1 | 0.0 | 80.0 | 0 | 49271 | 47681 | 96951 |
| reach | incremental-fec | 1 | 0.00 | 24.7765 | 11.1447 | 15.9774 | 22.2029 | 3.00 | 0.353 | 26.1 | 399.9 | 0.0 | 1999 | 0 | 15279 | 36958 |
| reach | incremental-fec | 1 | 0.10 | 24.0064 | 11.0490 | 12.8183 | 22.4222 | 3.00 | 0.353 | 27.1 | 64.4 | 48.0 | 322 | 14543 | 15279 | 37729 |
| reach | incremental-fec | 1 | 0.20 | 23.7951 | 10.3646 | 13.0308 | 24.1633 | 3.00 | 0.353 | 27.7 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| reach | incremental-fec | 1 | 0.30 | 52.6479 | 23.0868 | 28.6543 | 28.8844 | 3.00 | 0.353 | 28.5 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| reach | incremental-fec | 1 | 0.40 | 23.5599 | 10.5502 | 12.9286 | 13.1363 | 3.00 | 0.353 | 29.3 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| reach | incremental-fec | 1 | 0.50 | 23.3775 | 10.4446 | 12.5796 | 13.2221 | 3.00 | 0.353 | 29.9 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| loop | incremental-fec-cached | 1 | — | 22.0092 | 1.9334 | 2.1784 | 2.3346 | 3.00 | 0.353 | 30.1 | 0.0 | 80.0 | 0 | 49271 | 47681 | 96951 |
| loop | incremental-fec | 1 | 0.00 | 23.9270 | 2.9796 | 3.2481 | 3.3161 | 3.00 | 0.353 | 30.1 | 399.9 | 0.0 | 1999 | 0 | 15279 | 36958 |
| loop | incremental-fec | 1 | 0.10 | 25.4496 | 3.1313 | 4.4183 | 4.9115 | 3.00 | 0.353 | 30.1 | 64.4 | 48.0 | 322 | 14543 | 15279 | 37729 |
| loop | incremental-fec | 1 | 0.20 | 24.2074 | 2.9984 | 3.3036 | 3.3164 | 3.00 | 0.353 | 30.1 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| loop | incremental-fec | 1 | 0.30 | 23.8153 | 3.1616 | 7.0065 | 7.7244 | 3.00 | 0.353 | 30.1 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| loop | incremental-fec | 1 | 0.40 | 52.3730 | 5.1059 | 7.4365 | 8.3833 | 3.00 | 0.353 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |
| loop | incremental-fec | 1 | 0.50 | 24.0943 | 3.0651 | 3.8098 | 3.8263 | 3.00 | 0.353 | 30.4 | 0.0 | 80.0 | 0 | 23760 | 15279 | 39039 |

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
