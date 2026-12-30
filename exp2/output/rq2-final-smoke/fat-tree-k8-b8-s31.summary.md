# DSRVM RQ2 fat-tree benchmark

**Topology:** k=8, 80 switches, 32 edge switches, 32 destination subnets.
**Workload SHA-256:** `5468b6b96f951cddbf90f4ad098a31d57f266c14bd5b4c90e4f2d67f69378ead`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| loop | rebuild | 1 | 26.2630 | 10.8689 | 22.4659 | 22.4659 | 5.67 | 0.373 | 101.4 |
| loop | rebuild | 4 | 31.9627 | 140.9330 | 207.8986 | 207.8986 | 5.67 | 0.373 | 102.3 |
| loop | incremental-interval | 1 | 10.0768 | 0.6193 | 3.1988 | 3.1988 | 5.67 | 0.373 | 102.3 |
| loop | incremental-interval | 4 | 38.0204 | 16.7642 | 49.1221 | 49.1221 | 5.67 | 0.373 | 102.3 |
| loop | incremental-safe-set | 1 | 18.7126 | 0.8967 | 2.7326 | 2.7326 | 5.67 | 0.373 | 102.3 |
| loop | incremental-safe-set | 4 | 47.6166 | 40.0272 | 55.3600 | 55.3600 | 5.67 | 0.373 | 102.4 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
