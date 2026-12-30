# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `2fe496436e873404b80314e30a2d6c22241bcb4f6e2ab6a26c45372e222c64f2`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 746.2152 | 565.8245 | 1127.8105 | 1242.5845 | 3.00 | 0.340 | 134.8 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| reach | incremental-fec | 1 | 0.00 | 428.0031 | 608.7533 | 1003.9331 | 1062.5371 | 3.00 | 0.340 | 145.0 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.10 | 372.8181 | 567.8857 | 1063.4182 | 1211.0416 | 3.00 | 0.340 | 156.2 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.20 | 348.6479 | 567.8700 | 965.7910 | 1216.9942 | 3.00 | 0.340 | 166.3 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.30 | 659.3496 | 477.1531 | 1042.4059 | 1199.8746 | 3.00 | 0.340 | 176.4 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| reach | incremental-fec | 1 | 0.40 | 368.2244 | 575.0211 | 999.3024 | 1106.0349 | 3.00 | 0.340 | 187.6 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| reach | incremental-fec | 1 | 0.50 | 487.4913 | 446.0673 | 1064.4638 | 1229.6270 | 3.00 | 0.340 | 197.5 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec-cached | 1 | — | 346.2881 | 14.3939 | 31.9737 | 44.4400 | 3.00 | 0.340 | 188.8 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| loop | incremental-fec | 1 | 0.00 | 369.1068 | 21.7665 | 44.8261 | 45.0533 | 3.00 | 0.340 | 186.7 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.10 | 347.7896 | 21.4218 | 42.9217 | 47.8968 | 3.00 | 0.340 | 185.9 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.20 | 400.9789 | 21.3043 | 44.8816 | 45.6847 | 3.00 | 0.340 | 185.9 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.30 | 523.1840 | 21.1664 | 44.5712 | 48.8566 | 3.00 | 0.340 | 185.9 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| loop | incremental-fec | 1 | 0.40 | 842.1878 | 22.9408 | 58.7804 | 62.1332 | 3.00 | 0.340 | 185.9 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec | 1 | 0.50 | 774.7252 | 33.1056 | 62.5907 | 69.3142 | 3.00 | 0.340 | 185.9 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |

## Interpretation guardrails

- `rebuild` reconstructs the interval relation for every post-batch snapshot.
- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.
- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.
- `incremental-fec-cached` is a frozen copy of the prior cached-successor implementation and serves as a same-workload baseline. `incremental-fec` applies the new packed representation policy; its `--fec-min-savings` sweep requires a minimum estimated memory saving before selecting packed FEC. Compare thresholds against the cached baseline rather than treating one as optimal. Both engines are serial. The structure estimate reports mask, fallback, and successor-index storage; process-tree RSS remains the authority for total memory.
- The FEC update path merges sorted old/new successor indexes and batches packet-class partition remapping for newly introduced and retired boundaries.
- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.
- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.
- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.
- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.

This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.
