# RQ2 smoke-run index

These runs validate that the generated fat-tree workloads execute and that all measured states agree with the independent graph-walk oracle. They are **harness smoke tests, not publication-quality measurements**: the repeat counts are intentionally small and the configurations are not a multi-seed matrix.

| Fat-tree k | Switches | Edge switches / destination subnets | Batch size | Tracks | Worker counts | Workload SHA-256 |
|---:|---:|---:|---:|---|---|---|
| 16 | 320 | 128 / 128 | 16 | loop | 1, 4 | `fdd06eabd732dbd4c8ee61c1b51be7c1bc6fd06d34228704b674f58f3e576745` |
| 4 | 20 | 8 / 8 | 3 | loop, reach | 1, 2 | `ee9944bfab354f4e4a0ecafc3f524c94b6d381492527b477e2a89e4aea12ed5a` |
| 8 | 80 | 32 / 32 | 8 | loop | 1, 4 | `5468b6b96f951cddbf90f4ad098a31d57f266c14bd5b4c90e4f2d67f69378ead` |

## Findings to carry into the full matrix

- The k=4 run exercised reachability and loop tracks. The k=8 and k=16 runs exercised the loop track. Every engine/worker configuration completed and matched the independent walk at every initial/post-batch state.
- The positive loop was inserted, remained detectable through unrelated batches, and disappeared after restoration of the original forwarding state.
- The process-pool implementation was slower than serial execution in these smoke runs. This is reported as an implementation limitation; do not claim parallel speedup from these data.
- Use the raw JSON and workload JSON files to reproduce each exact smoke run. The SHA-256 digest identifies the generated workload.

Each corresponding `*.summary.md` contains the per-engine timing table. Treat its medians and percentiles as sanity checks only, not as inferential results.
