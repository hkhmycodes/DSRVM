# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `ee9944bfab354f4e4a0ecafc3f524c94b6d381492527b477e2a89e4aea12ed5a`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | rebuild | 1 | 0.6069 | 1.2374 | 1.7035 | 1.7035 | 2.33 | 0.428 | 23.1 | — | — | — |
| reach | incremental-interval | 1 | 0.5990 | 0.4391 | 0.6068 | 0.6068 | 2.33 | 0.428 | 23.3 | — | — | — |
| reach | incremental-safe-set | 1 | 0.7910 | 0.4355 | 0.6214 | 0.6214 | 2.33 | 0.428 | 23.3 | — | — | — |
| reach | incremental-fec | 1 | 1.1739 | 0.7139 | 0.9622 | 0.9622 | 2.33 | 0.428 | 23.3 | 0.0 | 20.0 | 10016 |
| loop | rebuild | 1 | 0.6222 | 0.8521 | 0.9955 | 0.9955 | 2.33 | 0.428 | 23.3 | — | — | — |
| loop | incremental-interval | 1 | 0.5800 | 0.1621 | 0.2109 | 0.2109 | 2.33 | 0.428 | 23.3 | — | — | — |
| loop | incremental-safe-set | 1 | 0.6971 | 0.1256 | 0.1912 | 0.1912 | 2.33 | 0.428 | 23.3 | — | — | — |
| loop | incremental-fec | 1 | 1.0930 | 0.6033 | 0.8837 | 0.8837 | 2.33 | 0.428 | 23.3 | 0.0 | 20.0 | 10016 |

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
