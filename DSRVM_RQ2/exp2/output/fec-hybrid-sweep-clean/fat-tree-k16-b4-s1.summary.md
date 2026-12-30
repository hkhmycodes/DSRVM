# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `f40df8022ec2a2ff6dcd187429504a144e96a5d8b6d8d952bb47b6c50a996f78`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 615.0887 | 535.2148 | 983.0021 | 1070.2334 | 3.00 | 0.335 | 135.1 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| reach | incremental-fec | 1 | 0.00 | 431.6666 | 612.4294 | 1190.3935 | 1274.5020 | 3.00 | 0.335 | 145.3 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.10 | 495.8556 | 646.0820 | 1125.6437 | 1294.6103 | 3.00 | 0.335 | 155.8 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.20 | 460.6149 | 593.0478 | 992.1382 | 1017.4032 | 3.00 | 0.335 | 166.0 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.30 | 411.0391 | 607.2799 | 1100.7523 | 1200.0898 | 3.00 | 0.335 | 176.7 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| reach | incremental-fec | 1 | 0.40 | 575.3447 | 640.8797 | 893.6399 | 1402.8674 | 3.00 | 0.335 | 187.3 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| reach | incremental-fec | 1 | 0.50 | 373.4681 | 413.4362 | 851.5853 | 1117.7348 | 3.00 | 0.335 | 196.8 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec-cached | 1 | — | 365.2496 | 20.1375 | 33.4488 | 34.7487 | 3.00 | 0.335 | 189.3 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| loop | incremental-fec | 1 | 0.00 | 794.1925 | 20.4643 | 50.9632 | 51.1864 | 3.00 | 0.335 | 186.7 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.10 | 353.6987 | 41.2285 | 58.9516 | 62.1498 | 3.00 | 0.335 | 186.4 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.20 | 540.8036 | 21.1508 | 45.0246 | 55.0900 | 3.00 | 0.335 | 186.4 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.30 | 373.1655 | 27.9168 | 56.3650 | 81.4954 | 3.00 | 0.335 | 186.4 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| loop | incremental-fec | 1 | 0.40 | 887.3871 | 23.0462 | 31.6822 | 53.3581 | 3.00 | 0.335 | 186.4 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec | 1 | 0.50 | 870.4616 | 22.0041 | 29.6852 | 31.9857 | 3.00 | 0.335 | 186.4 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |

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
