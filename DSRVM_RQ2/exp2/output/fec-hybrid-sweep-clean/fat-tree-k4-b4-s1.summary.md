# DSRVM RQ2 fat-tree benchmark

**Topology:** k=4, 20 switches, 8 edge switches, 8 destination subnets.
**Workload SHA-256:** `a8c0fa61843586ee3b3db5361092c913e5f79cc61298f8be6d6c2ff44270ef65`

All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.

| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reach | incremental-fec-cached | 1 | — | 1.8736 | 0.8642 | 1.1875 | 1.7760 | 3.00 | 0.429 | 18.0 | 0.0 | 20.0 | 0 | 8823 | 8434 | 17257 |
| reach | incremental-fec | 1 | 0.00 | 2.6067 | 1.4470 | 2.3005 | 2.3374 | 3.00 | 0.429 | 18.7 | 67.9 | 0.0 | 136 | 0 | 3424 | 8355 |
| reach | incremental-fec | 1 | 0.10 | 2.1483 | 1.3222 | 1.9436 | 2.0354 | 3.00 | 0.429 | 19.0 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.20 | 2.5393 | 1.6703 | 1.9763 | 2.1156 | 3.00 | 0.429 | 19.1 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.30 | 2.1205 | 1.3001 | 1.5418 | 1.6993 | 3.00 | 0.429 | 19.1 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.40 | 2.1199 | 1.1814 | 1.3270 | 1.3449 | 3.00 | 0.429 | 19.4 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| reach | incremental-fec | 1 | 0.50 | 1.9917 | 1.1443 | 1.3738 | 1.5425 | 3.00 | 0.429 | 19.4 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec-cached | 1 | — | 1.8133 | 0.5988 | 0.7151 | 0.7241 | 3.00 | 0.429 | 19.4 | 0.0 | 20.0 | 0 | 8823 | 8434 | 17257 |
| loop | incremental-fec | 1 | 0.00 | 2.2968 | 0.9389 | 1.0515 | 1.9924 | 3.00 | 0.429 | 19.4 | 67.9 | 0.0 | 136 | 0 | 3424 | 8355 |
| loop | incremental-fec | 1 | 0.10 | 2.0125 | 0.8315 | 1.0629 | 1.1173 | 3.00 | 0.429 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.20 | 1.9996 | 0.8166 | 0.9742 | 2.8005 | 3.00 | 0.429 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.30 | 1.9724 | 0.8024 | 1.0230 | 1.0735 | 3.00 | 0.429 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.40 | 1.9460 | 0.8162 | 1.0365 | 2.0618 | 3.00 | 0.429 | 19.6 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |
| loop | incremental-fec | 1 | 0.50 | 2.0999 | 0.8116 | 1.0095 | 1.0271 | 3.00 | 0.429 | 19.9 | 0.0 | 20.0 | 0 | 5336 | 3424 | 8759 |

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
