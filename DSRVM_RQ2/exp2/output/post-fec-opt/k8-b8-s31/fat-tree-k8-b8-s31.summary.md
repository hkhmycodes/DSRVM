# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `5468b6b96f951cddbf90f4ad098a31d57f266c14bd5b4c90e4f2d67f69378ead`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| loop | rebuild | 1 | 12.0639 | 13.8356 | 28.3560 | 28.3560 | 5.67 | 0.373 | 28.7 | — | — | — |
| loop | incremental-interval | 1 | 17.6332 | 1.4197 | 3.9060 | 3.9060 | 5.67 | 0.373 | 28.9 | — | — | — |
| loop | incremental-safe-set | 1 | 17.0956 | 1.0396 | 3.5202 | 3.5202 | 5.67 | 0.373 | 28.9 | — | — | — |
| loop | incremental-fec | 1 | 13.8486 | 1.9782 | 6.0680 | 6.0680 | 5.67 | 0.373 | 28.9 | 0.0 | 80.0 | 102085 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- `incremental-fec` stores per-device action-equivalence groups as adaptive packet-class masks and maintains a cached successor-to-class index for bit-sliced traversal and old/new reverse-reachable source/class updates. The engine is serial. Its FEC-structure byte estimate is shallow and includes action representations plus the successor index, but excludes verification caches; sampled process-tree RSS is authoritative.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
