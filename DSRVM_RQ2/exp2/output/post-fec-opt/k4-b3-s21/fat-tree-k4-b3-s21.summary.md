# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `ee9944bfab354f4e4a0ecafc3f524c94b6d381492527b477e2a89e4aea12ed5a`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | rebuild | 1 | 0.6750 | 5.5876 | 7.5062 | 7.5062 | 2.33 | 0.428 | 23.1 | — | — | — |
| reach | incremental-interval | 1 | 1.8535 | 1.1501 | 1.9596 | 1.9596 | 2.33 | 0.428 | 23.5 | — | — | — |
| reach | incremental-safe-set | 1 | 1.9327 | 0.9324 | 1.3044 | 1.3044 | 2.33 | 0.428 | 23.5 | — | — | — |
| reach | incremental-fec | 1 | 0.9659 | 0.5193 | 0.6585 | 0.6585 | 2.33 | 0.428 | 23.5 | 0.0 | 20.0 | 18304 |
| loop | rebuild | 1 | 0.5777 | 0.8397 | 0.9340 | 0.9340 | 2.33 | 0.428 | 23.5 | — | — | — |
| loop | incremental-interval | 1 | 0.6951 | 0.1620 | 0.2679 | 0.2679 | 2.33 | 0.428 | 23.5 | — | — | — |
| loop | incremental-safe-set | 1 | 0.8753 | 0.1514 | 0.1955 | 0.1955 | 2.33 | 0.428 | 23.5 | — | — | — |
| loop | incremental-fec | 1 | 1.2806 | 0.3925 | 0.5013 | 0.5013 | 2.33 | 0.428 | 23.5 | 0.0 | 20.0 | 18304 |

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
