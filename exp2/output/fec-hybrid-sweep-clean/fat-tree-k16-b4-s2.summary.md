# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `47fd045d8c99b5c3d9be05710064e23dc470b50495e5c9d34cad30d3b95ab698`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 348.9325 | 591.7528 | 1000.0878 | 1130.9343 | 3.00 | 0.335 | 134.8 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| reach | incremental-fec | 1 | 0.00 | 405.5044 | 463.0300 | 937.3351 | 1160.0914 | 3.00 | 0.335 | 145.2 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.10 | 408.5034 | 559.1601 | 961.8979 | 1084.4346 | 3.00 | 0.335 | 155.2 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.20 | 352.1398 | 575.2036 | 1058.3486 | 1180.9688 | 3.00 | 0.335 | 165.6 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.30 | 338.0485 | 500.4936 | 852.4662 | 1040.9387 | 3.00 | 0.335 | 175.7 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| reach | incremental-fec | 1 | 0.40 | 372.7350 | 488.9636 | 1006.4080 | 1111.9323 | 3.00 | 0.335 | 186.1 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| reach | incremental-fec | 1 | 0.50 | 759.1653 | 412.2693 | 860.7423 | 1043.7378 | 3.00 | 0.335 | 196.3 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec-cached | 1 | — | 425.1886 | 15.0985 | 43.4441 | 47.0437 | 3.00 | 0.335 | 189.6 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| loop | incremental-fec | 1 | 0.00 | 448.7697 | 21.1862 | 42.8031 | 44.9887 | 3.00 | 0.335 | 186.2 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.10 | 363.9979 | 21.4867 | 42.0385 | 42.9383 | 3.00 | 0.335 | 186.0 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.20 | 430.5465 | 21.6921 | 48.3655 | 48.8815 | 3.00 | 0.335 | 186.0 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.30 | 343.3611 | 21.6414 | 44.3662 | 47.4161 | 3.00 | 0.335 | 186.0 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| loop | incremental-fec | 1 | 0.40 | 601.5811 | 20.6138 | 48.3529 | 49.1853 | 3.00 | 0.335 | 186.0 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec | 1 | 0.50 | 411.5110 | 21.6324 | 48.9545 | 50.6908 | 3.00 | 0.335 | 186.0 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |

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
