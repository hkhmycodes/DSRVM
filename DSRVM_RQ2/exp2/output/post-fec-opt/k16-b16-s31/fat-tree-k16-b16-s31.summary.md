# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `fdd06eabd732dbd4c8ee61c1b51be7c1bc6fd06d34228704b674f58f3e576745`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| loop | rebuild | 1 | 203.5608 | 265.9167 | 378.9219 | 378.9219 | 11.00 | 0.349 | 116.4 | — | — | — |
| loop | incremental-interval | 1 | 243.8249 | 12.9527 | 33.4342 | 33.4342 | 11.00 | 0.349 | 116.6 | — | — | — |
| loop | incremental-safe-set | 1 | 197.0914 | 9.3103 | 12.3560 | 12.3560 | 11.00 | 0.349 | 116.6 | — | — | — |
| loop | incremental-fec | 1 | 329.0874 | 14.9788 | 41.2620 | 41.2620 | 11.00 | 0.349 | 116.8 | 256.4 | 192.0 | 665342 |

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
