# Hybrid packed-FEC optimization

This branch is based on `perf/rq2-fec-compact-memory`. It is intentionally separate from PR #5 and keeps the packed-memory design.

## Implemented changes

1. **Speed-aware FEC selection.** Each device uses a packed FEC only when its estimated storage is smaller than the compact action-ID fallback by at least `fec_min_saving`. The default is 0.20 (20%). The policy is configurable at model construction and through the benchmark CLI.
2. **Merge-based successor traversal.** `PackedSuccessorIndex.iter_merged()` merges sorted old/new target arrays and decodes each mask once. Both changed-mask detection and `_safe_closure()` use this traversal; changed-mask detection visits only modified devices.
3. **Batched partition remapping.** New boundaries are inserted in one pass per atomic update. Retired boundaries are collapsed in one pass after equality checks. Final-state boundary accounting avoids introducing a boundary that is transient within the batch.
4. **Compact successor-by-class lookup.** Deferred. It will only be added after profiling shows that `_recompute_loop_class()` is still a significant contributor; adding a second per-device/per-class index before measuring would increase memory without evidence.

## Same-workload baseline

`fec_cached_successors.py` is a frozen copy of `DSRVM_RQ2/exp2/fec.py` from `perf/rq2-fec-cached-successors` at the start of this branch. It is exposed as the `incremental-fec-cached` engine. The optimized implementation is `incremental-fec`.

The orchestrator runs the cached baseline and each selected FEC threshold against the same generated workload, checks every measured snapshot against the independent graph-walk oracle, and records median/P95/P99 update-to-verdict latency, process-tree RSS, and FEC structure bytes.

## Run the recommended matrix

From this directory on the Ubuntu VM:

```bash
bash run_fec_matrix.sh
```

Defaults: k = 4, 8, 16; seeds = 1, 2, 3, 4, 5; thresholds = 0.0, 0.1, 0.2, 0.3, 0.4, 0.5; one warmup; five measured repetitions. The script runs both loop and reachability tracks and compares the new policies with the frozen cached-successor implementation.

The matrix can be narrowed or extended using environment variables, for example:

```bash
K_VALUES="4 8" SEEDS="11 12 13" REPEATS=7 bash run_fec_matrix.sh
```

Results are written to `output/fec-hybrid-sweep/` as workload JSON, result JSON, and Markdown summaries. Keep the raw JSON files: they contain per-snapshot timings and memory values.

## Evaluation rules

- Compare each optimized threshold with `incremental-fec-cached` for the same k, seed, batch size, and track.
- Report median and P95 update-to-verdict latency, plus process-tree RSS and `fec_structure_bytes`.
- Verify all verdicts and snapshot counts; the runner aborts if the independent oracle or repeat determinism check fails.
- Assess the k=16 structure-memory target separately from full process RSS. The structure metric excludes interpreter/runtime and verification-cache overhead.
- Do not select a threshold solely because it meets the memory target. Choose the lowest threshold that achieves the agreed memory reduction while keeping median and P95 update latency within the target.
- Do not claim the acceptance targets are met until the matrix has actually been run on the same host/software environment for both engines.

## Current acceptance targets

| Metric | Target |
|---|---:|
| k=16 FEC structure memory | below 400 KB |
| Memory reduction vs cached-successor baseline | at least 40% |
| Median update latency | within 15% of cached-successor |
| Verdict correctness | all snapshots match the independent oracle |
| P95 latency | no major regression |
