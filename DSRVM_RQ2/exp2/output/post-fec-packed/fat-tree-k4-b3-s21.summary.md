# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `ee9944bfab354f4e4a0ecafc3f524c94b6d381492527b477e2a89e4aea12ed5a`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-safe-set | 1 | 0.7072 | 0.4418 | 0.6303 | 0.6303 | 2.33 | 0.428 | 25.1 | — | — | — | — | — | — |
| reach | incremental-fec | 1 | 4.5291 | 2.4441 | 3.3301 | 3.3301 | 2.33 | 0.428 | 25.2 | 68.0 | 0.0 | 136 | 0 | 3744 | 9316 |
| loop | incremental-safe-set | 1 | 0.8196 | 0.1325 | 0.1547 | 0.1547 | 2.33 | 0.428 | 25.5 | — | — | — | — | — | — |
| loop | incremental-fec | 1 | 1.4770 | 0.7630 | 1.0111 | 1.0111 | 2.33 | 0.428 | 25.5 | 68.0 | 0.0 | 136 | 0 | 3744 | 9316 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- `incremental-fec` chooses between packed action-equivalence masks and compact action-ID arrays per device, then maintains a packed successor-to-class index for bit-sliced traversal and old/new reverse-reachable source/class updates. The engine is serial. The structure estimate reports mask, fallback, and successor-index storage; process-tree RSS remains the authority for total memory.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
