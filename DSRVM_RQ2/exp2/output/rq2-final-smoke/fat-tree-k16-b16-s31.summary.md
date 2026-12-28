# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `fdd06eabd732dbd4c8ee61c1b51be7c1bc6fd06d34228704b674f58f3e576745`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| loop | rebuild | 1 | 440.2106 | 153.6350 | 400.2614 | 400.2614 | 11.00 | 0.349 | 188.3 |
| loop | rebuild | 4 | 565.5108 | 322.6161 | 2217.9921 | 2217.9921 | 11.00 | 0.349 | 197.7 |
| loop | incremental-interval | 1 | 131.2631 | 9.3156 | 11.5561 | 11.5561 | 11.00 | 0.349 | 197.7 |
| loop | incremental-interval | 4 | 1109.0403 | 127.8555 | 214.2501 | 214.2501 | 11.00 | 0.349 | 197.7 |
| loop | incremental-safe-set | 1 | 315.4421 | 7.9251 | 14.3374 | 14.3374 | 11.00 | 0.349 | 197.7 |
| loop | incremental-safe-set | 4 | 1422.6412 | 95.0110 | 280.2595 | 280.2595 | 11.00 | 0.349 | 198.1 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
