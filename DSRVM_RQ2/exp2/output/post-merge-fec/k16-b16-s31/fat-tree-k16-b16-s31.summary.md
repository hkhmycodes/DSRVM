# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `fdd06eabd732dbd4c8ee61c1b51be7c1bc6fd06d34228704b674f58f3e576745`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| loop | rebuild | 1 | 178.4854 | 225.7176 | 314.7493 | 314.7493 | 11.00 | 0.349 | 116.3 | — | — | — |
| loop | incremental-interval | 1 | 187.6070 | 13.1044 | 13.7410 | 13.7410 | 11.00 | 0.349 | 116.4 | — | — | — |
| loop | incremental-safe-set | 1 | 194.7214 | 9.2380 | 10.2406 | 10.2406 | 11.00 | 0.349 | 116.4 | — | — | — |
| loop | incremental-fec | 1 | 269.6937 | 39.6906 | 53.7534 | 53.7534 | 11.00 | 0.349 | 116.7 | 256.4 | 192.0 | 380687 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- `incremental-fec` stores per-device action-equivalence groups as adaptive packet-class masks, verifies the labelled graph with bit-sliced propagation, and incrementally refreshes old/new reverse-reachable source/class pairs. This initial FEC engine is serial; its FEC-structure byte estimate is shallow and excludes successor indexes and verification caches, so sampled process-tree RSS is authoritative.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
