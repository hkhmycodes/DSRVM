# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `ee9944bfab354f4e4a0ecafc3f524c94b6d381492527b477e2a89e4aea12ed5a`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | rebuild | 1 | 0.2802 | 0.5122 | 1.1052 | 1.1052 | 2.33 | 0.428 | 96.5 |
| reach | rebuild | 2 | 3.6821 | 7.1609 | 140.5937 | 140.5937 | 2.33 | 0.428 | 97.2 |
| reach | incremental-interval | 1 | 0.2581 | 0.1653 | 0.2272 | 0.2272 | 2.33 | 0.428 | 97.2 |
| reach | incremental-interval | 2 | 3.4459 | 3.7282 | 16.2468 | 16.2468 | 2.33 | 0.428 | 97.2 |
| reach | incremental-safe-set | 1 | 0.3057 | 0.2396 | 0.5488 | 0.5488 | 2.33 | 0.428 | 97.3 |
| reach | incremental-safe-set | 2 | 4.7470 | 4.1117 | 8.5389 | 8.5389 | 2.33 | 0.428 | 97.5 |
| loop | rebuild | 1 | 0.2146 | 0.7562 | 1.7636 | 1.7636 | 2.33 | 0.428 | 97.5 |
| loop | rebuild | 2 | 2.5716 | 4.6153 | 14.1183 | 14.1183 | 2.33 | 0.428 | 97.6 |
| loop | incremental-interval | 1 | 2.5481 | 0.1050 | 1.4923 | 1.4923 | 2.33 | 0.428 | 97.6 |
| loop | incremental-interval | 2 | 2.1564 | 3.2217 | 9.0749 | 9.0749 | 2.33 | 0.428 | 97.6 |
| loop | incremental-safe-set | 1 | 0.5383 | 0.0675 | 0.1020 | 0.1020 | 2.33 | 0.428 | 97.7 |
| loop | incremental-safe-set | 2 | 2.7627 | 3.6328 | 9.4835 | 9.4835 | 2.33 | 0.428 | 97.7 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
