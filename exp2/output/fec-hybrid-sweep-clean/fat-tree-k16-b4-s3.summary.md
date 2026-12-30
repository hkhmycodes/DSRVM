# DSRVM RQ2 fat-tree benchmark

**Topology:** k=16, 320 switches, 128 edge switches, 128 destination subnets.
**Workload SHA-256:** `ee3c145de4e95c83f390d8e5539663cb73a37883620dde74de2b4a1e6bf27639`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 384.9344 | 460.3776 | 968.6677 | 1162.5991 | 3.00 | 0.338 | 134.5 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| reach | incremental-fec | 1 | 0.00 | 502.1329 | 637.7202 | 1195.1787 | 1223.1092 | 3.00 | 0.338 | 145.2 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.10 | 341.9251 | 575.9452 | 879.0721 | 1136.4782 | 3.00 | 0.338 | 155.1 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.20 | 654.7373 | 641.3984 | 1287.4922 | 1742.6023 | 3.00 | 0.338 | 165.6 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| reach | incremental-fec | 1 | 0.30 | 378.5421 | 531.0655 | 1158.6603 | 1309.2637 | 3.00 | 0.338 | 176.5 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| reach | incremental-fec | 1 | 0.40 | 372.1612 | 576.1132 | 1243.8893 | 1491.8041 | 3.00 | 0.338 | 187.1 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| reach | incremental-fec | 1 | 0.50 | 451.9139 | 724.2672 | 1082.2811 | 1087.6513 | 3.00 | 0.338 | 197.2 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec-cached | 1 | — | 357.9650 | 31.2676 | 44.7342 | 44.9511 | 3.00 | 0.338 | 188.9 | 256.4 | 192.0 | 11275 | 282853 | 287202 | 641796 |
| loop | incremental-fec | 1 | 0.00 | 435.4405 | 26.1743 | 61.3976 | 69.3721 | 3.00 | 0.338 | 186.5 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.10 | 826.2889 | 20.9262 | 26.5360 | 31.7364 | 3.00 | 0.338 | 186.5 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.20 | 785.2132 | 19.3625 | 46.4922 | 47.5777 | 3.00 | 0.338 | 186.5 | 256.4 | 192.0 | 4359 | 83582 | 101376 | 220103 |
| loop | incremental-fec | 1 | 0.30 | 364.9395 | 25.0829 | 52.9650 | 64.4232 | 3.00 | 0.338 | 186.5 | 255.1 | 192.4 | 4337 | 83752 | 101376 | 220147 |
| loop | incremental-fec | 1 | 0.40 | 542.0771 | 20.7249 | 46.0050 | 48.1276 | 3.00 | 0.338 | 186.5 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |
| loop | incremental-fec | 1 | 0.50 | 358.5670 | 26.7396 | 47.4574 | 56.2067 | 3.00 | 0.338 | 186.5 | 0.0 | 320.0 | 0 | 133952 | 101376 | 235328 |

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
