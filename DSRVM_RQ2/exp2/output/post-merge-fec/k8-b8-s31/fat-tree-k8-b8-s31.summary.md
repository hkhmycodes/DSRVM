# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `5468b6b96f951cddbf90f4ad098a31d57f266c14bd5b4c90e4f2d67f69378ead`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| loop | rebuild | 1 | 9.9179 | 12.5885 | 14.3800 | 14.3800 | 5.67 | 0.373 | 28.7 | — | — | — |
| loop | incremental-interval | 1 | 10.0260 | 1.2922 | 1.6785 | 1.6785 | 5.67 | 0.373 | 28.8 | — | — | — |
| loop | incremental-safe-set | 1 | 11.2420 | 0.8416 | 1.0388 | 1.0388 | 5.67 | 0.373 | 28.8 | — | — | — |
| loop | incremental-fec | 1 | 15.5531 | 4.5664 | 5.2877 | 5.2877 | 5.67 | 0.373 | 28.8 | 0.0 | 80.0 | 55030 |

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
