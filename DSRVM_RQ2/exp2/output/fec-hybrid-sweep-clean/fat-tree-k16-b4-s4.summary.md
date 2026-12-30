# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `ec4a4dad87b004ff767cce8d61558b78ccec1e8103a51c34816b74be3d69efce`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 728.3055 | 515.6643 | 1033.8423 | 1036.5926 | 3.00 | 0.341 | 135.6 | 256.4 | 192.0 | 11275 | 282843 | 287192 | 641778 |
| reach | incremental-fec | 1 | 0.00 | 512.7947 | 559.5148 | 937.8622 | 1053.2235 | 3.00 | 0.341 | 146.3 | 256.4 | 192.0 | 4359 | 83582 | 101373 | 220100 |
| reach | incremental-fec | 1 | 0.10 | 434.2506 | 538.4264 | 920.2212 | 933.9836 | 3.00 | 0.341 | 155.9 | 256.4 | 192.0 | 4359 | 83582 | 101373 | 220100 |
| reach | incremental-fec | 1 | 0.20 | 375.8162 | 544.9556 | 1016.2954 | 1135.7339 | 3.00 | 0.341 | 166.3 | 256.4 | 192.0 | 4359 | 83582 | 101373 | 220100 |
| reach | incremental-fec | 1 | 0.30 | 638.9437 | 618.9524 | 983.4628 | 1203.0261 | 3.00 | 0.341 | 176.6 | 255.1 | 192.4 | 4337 | 83751 | 101373 | 220143 |
| reach | incremental-fec | 1 | 0.40 | 686.6058 | 695.5788 | 1336.1985 | 1468.1800 | 3.00 | 0.341 | 186.7 | 0.0 | 320.0 | 0 | 133951 | 101373 | 235324 |
| reach | incremental-fec | 1 | 0.50 | 406.6465 | 471.4106 | 719.3411 | 780.7183 | 3.00 | 0.341 | 197.1 | 0.0 | 320.0 | 0 | 133951 | 101373 | 235324 |
| loop | incremental-fec-cached | 1 | — | 385.6600 | 15.2094 | 25.2293 | 27.8263 | 3.00 | 0.341 | 189.9 | 256.4 | 192.0 | 11275 | 282843 | 287192 | 641778 |
| loop | incremental-fec | 1 | 0.00 | 400.4419 | 22.1880 | 29.9005 | 34.9121 | 3.00 | 0.341 | 186.6 | 256.4 | 192.0 | 4359 | 83582 | 101373 | 220100 |
| loop | incremental-fec | 1 | 0.10 | 360.7385 | 20.6876 | 25.3092 | 25.5696 | 3.00 | 0.341 | 186.3 | 256.4 | 192.0 | 4359 | 83582 | 101373 | 220100 |
| loop | incremental-fec | 1 | 0.20 | 490.8792 | 24.4724 | 52.8658 | 60.1120 | 3.00 | 0.341 | 186.3 | 256.4 | 192.0 | 4359 | 83582 | 101373 | 220100 |
| loop | incremental-fec | 1 | 0.30 | 543.2209 | 20.9170 | 41.7646 | 43.7720 | 3.00 | 0.341 | 186.3 | 255.1 | 192.4 | 4337 | 83751 | 101373 | 220143 |
| loop | incremental-fec | 1 | 0.40 | 690.5588 | 22.2259 | 64.8440 | 64.9939 | 3.00 | 0.341 | 186.3 | 0.0 | 320.0 | 0 | 133951 | 101373 | 235324 |
| loop | incremental-fec | 1 | 0.50 | 789.3499 | 21.5342 | 50.1491 | 54.8911 | 3.00 | 0.341 | 186.3 | 0.0 | 320.0 | 0 | 133951 | 101373 | 235324 |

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
